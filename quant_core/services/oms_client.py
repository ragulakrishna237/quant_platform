import httpx
import structlog
from tenacity import (
    retry,
    stop_after_attempt,
    wait_exponential,
    wait_random,
    retry_if_exception_type,
)

from quant_core.models import OrderRequest, OrderAck, OrderStatus
from quant_core.resiliency.circuit_breaker import CircuitBreaker

logger = structlog.get_logger(__name__)

class BrokerUnavailableError(Exception):
    """Raised when the circuit breaker is OPEN."""
    pass

class OmsClientError(Exception):
    """Raised for 4xx errors from OMS (no retry)."""
    pass

class OmsServerError(Exception):
    """Raised for 5xx errors or timeouts from OMS (will be retried)."""
    pass

def is_retryable_error(exception: Exception) -> bool:
    return isinstance(exception, OmsServerError)

class OmsClient:
    def __init__(self, base_url: str, circuit_breaker: CircuitBreaker = None):
        self.base_url = base_url.rstrip("/")
        self.circuit_breaker = circuit_breaker or CircuitBreaker(failure_threshold=5, recovery_timeout=30.0)
        self.client = httpx.AsyncClient(timeout=5.0)

    @retry(
        retry=retry_if_exception_type(OmsServerError),
        stop=stop_after_attempt(5),
        wait=wait_exponential(multiplier=1, max=10) + wait_random(0, 1),
        reraise=True,
    )
    async def _post_order(self, order: OrderRequest) -> OrderAck:
        url = f"{self.base_url}/v1/orders"
        try:
            response = await self.client.post(
                url,
                json=order.model_dump(mode="json"),
            )
        except httpx.RequestError as e:
            logger.warning("oms_request_error", error=str(e), client_order_id=order.client_order_id)
            raise OmsServerError(f"OMS Request failed: {e}") from e

        if response.status_code >= 500:
            logger.warning("oms_server_error", status_code=response.status_code, client_order_id=order.client_order_id)
            raise OmsServerError(f"OMS Server error: {response.status_code}")
        elif response.status_code >= 400:
            logger.warning("oms_client_error", status_code=response.status_code, client_order_id=order.client_order_id)
            raise OmsClientError(f"OMS Client error: {response.status_code} - {response.text}")
        
        # 2xx success (including 200 idempotent replays)
        data = response.json()
        return OrderAck(
            order_id=data["order_id"],
            client_order_id=data["client_order_id"],
            status=OrderStatus(data["status"]),
        )

    async def submit_order(self, order: OrderRequest) -> OrderAck:
        if not self.circuit_breaker.can_execute():
            logger.error("submit_order_blocked", client_order_id=order.client_order_id, reason="broker_unavailable")
            raise BrokerUnavailableError("Broker is currently unavailable")

        try:
            ack = await self._post_order(order)
            self.circuit_breaker.record_success()
            return ack
        except OmsServerError as e:
            self.circuit_breaker.record_failure()
            raise BrokerUnavailableError("Broker became unavailable") from e
        except OmsClientError as e:
            # 4xx errors are not failures of the broker itself, do not trip circuit breaker
            self.circuit_breaker.record_success()
            raise e

    async def get_order_status(self, order_id: str) -> OrderAck:
        """Poll GET /v1/orders/{id}"""
        url = f"{self.base_url}/v1/orders/{order_id}"
        try:
            response = await self.client.get(url)
            response.raise_for_status()
            data = response.json()
            from quant_core.models import Side
            side_str = data.get("side")
            return OrderAck(
                order_id=data["order_id"],
                client_order_id=data["client_order_id"],
                status=OrderStatus(data["status"]),
                symbol=data.get("symbol"),
                side=Side(side_str) if side_str else None,
                price=data.get("price"),
                qty=data.get("qty")
            )
        except httpx.RequestError as e:
            raise OmsServerError(f"Request failed: {e}") from e
        except httpx.HTTPStatusError as e:
            if e.response.status_code >= 500:
                raise OmsServerError(f"Server error: {e.response.status_code}")
            raise OmsClientError(f"Client error: {e.response.status_code}")

    async def get_positions(self) -> dict[str, float]:
        """Poll GET /v1/positions"""
        url = f"{self.base_url}/v1/positions"
        try:
            response = await self.client.get(url)
            response.raise_for_status()
            # Assuming OMS returns a list of positions or a dict
            # e.g., [{"symbol": "AAPL", "qty": 100.0}, ...] or {"AAPL": 100.0}
            # Let's assume it returns a list of dicts with symbol and qty based on typical REST APIs
            data = response.json()
            if isinstance(data, list):
                return {item["symbol"]: float(item["qty"]) for item in data}
            elif isinstance(data, dict):
                # If it's already a dict like {"AAPL": {"qty": 100}} or {"AAPL": 100}
                result = {}
                for k, v in data.items():
                    if isinstance(v, dict) and "qty" in v:
                        result[k] = float(v["qty"])
                    else:
                        result[k] = float(v)
                return result
            return {}
        except httpx.RequestError as e:
            raise OmsServerError(f"Request failed: {e}") from e
        except httpx.HTTPStatusError as e:
            if e.response.status_code >= 500:
                raise OmsServerError(f"Server error: {e.response.status_code}")
            raise OmsClientError(f"Client error: {e.response.status_code}")

    async def poll_until_terminal(self, order_id: str, poll_interval: float = 1.0, max_attempts: int = 60) -> OrderAck:
        """Poll until status is FILLED, REJECTED, or CANCELED."""
        import asyncio
        for _ in range(max_attempts):
            try:
                ack = await self.get_order_status(order_id)
                if ack.status in (OrderStatus.FILLED, OrderStatus.REJECTED, OrderStatus.CANCELED):
                    return ack
            except Exception as e:
                logger.warning("poll_status_error", order_id=order_id, error=str(e))
            
            await asyncio.sleep(poll_interval)
            
        raise TimeoutError(f"Order {order_id} did not reach terminal state after {max_attempts} attempts.")

    async def monitor_and_dispatch(self, order_id: str, strategy: any, poll_interval: float = 1.0):
        """Poll order until terminal and dispatch to strategy.on_fill if filled."""
        try:
            ack = await self.poll_until_terminal(order_id, poll_interval=poll_interval)
            if ack.status == OrderStatus.FILLED:
                import datetime
                from quant_api.models import Fill, OrderSide
                
                # Convert quant_core Side to quant_api OrderSide
                side_map = {"BUY": OrderSide.BUY, "SELL": OrderSide.SELL}
                api_side = side_map.get(ack.side.value if ack.side else "BUY", OrderSide.BUY)
                
                fill = Fill(
                    fill_id=f"fill-{ack.order_id}",
                    order_id=ack.order_id,
                    symbol=ack.symbol or "UNKNOWN",
                    side=api_side,
                    quantity=ack.qty or 0.0,
                    price=ack.price or 0.0,
                    timestamp=datetime.datetime.now()
                )
                
                # Dispatch to sandbox
                if hasattr(strategy, 'on_fill'):
                    strategy.on_fill(fill)
                logger.info("dispatched_fill", order_id=ack.order_id, symbol=fill.symbol)
            else:
                logger.info("order_terminal_no_fill", order_id=ack.order_id, status=ack.status.value)
        except Exception as e:
            logger.error("monitor_and_dispatch_failed", order_id=order_id, error=str(e))

