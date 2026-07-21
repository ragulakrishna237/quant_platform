import time
import json
from typing import Any

import structlog
from prometheus_client import Counter

from quant_core.models import OrderRequest

logger = structlog.get_logger(__name__)

ORDERS_REJECTED = Counter("risk_orders_rejected_total", "Total orders rejected by risk layer", ["reason"])
ORDERS_PASSED = Counter("risk_orders_passed_total", "Total orders passed by risk layer")

class RiskService:
    """
    Risk layer that enforces staleness contracts and other risk checks.
    """
    def __init__(self, redis_client: Any, max_stale_s: float = 5.0, notional_cap: float = 100000.0, global_kill_switch: bool = False):
        self.redis = redis_client
        self.max_stale_s = max_stale_s
        self.notional_cap = notional_cap
        self.global_kill_switch = global_kill_switch

    def set_kill_switch(self, active: bool):
        self.global_kill_switch = active

    def set_notional_cap(self, cap: float):
        self.notional_cap = cap

    async def check_order(self, order: OrderRequest) -> bool:
        """
        Check if an order passes risk checks.
        Refuses orders when price is older than max_stale_s.
        Enforces notional caps and global kill switches.
        """
        symbol = order.symbol
        client_order_id = order.client_order_id

        # Kill switch check
        if self.global_kill_switch:
            logger.warning("order_rejected_kill_switch", symbol=symbol, client_order_id=client_order_id)
            ORDERS_REJECTED.labels(reason="kill_switch").inc()
            return False
        
        # Fetch last tick from Redis
        raw_tick = await self.redis.get(f"last:{symbol}")
        
        if not raw_tick:
            logger.warning("order_rejected_no_price", symbol=symbol, client_order_id=client_order_id)
            ORDERS_REJECTED.labels(reason="no_price").inc()
            return False
            
        try:
            tick_data = json.loads(raw_tick)
            ts_recv = tick_data.get("ts_recv")
            price = tick_data.get("price")
            
            if not ts_recv:
                logger.warning("order_rejected_missing_ts_recv", symbol=symbol, client_order_id=client_order_id)
                ORDERS_REJECTED.labels(reason="missing_ts_recv").inc()
                return False
                
            if price is None:
                logger.warning("order_rejected_missing_price", symbol=symbol, client_order_id=client_order_id)
                ORDERS_REJECTED.labels(reason="missing_price").inc()
                return False

            # Check staleness
            now_ns = time.time_ns()
            age_s = (now_ns - ts_recv) / 1e9
            
            if age_s > self.max_stale_s:
                logger.warning(
                    "order_rejected_stale_price", 
                    symbol=symbol, 
                    client_order_id=client_order_id,
                    age_s=age_s,
                    max_stale_s=self.max_stale_s
                )
                ORDERS_REJECTED.labels(reason="stale_price").inc()
                return False
                
            # Notional check
            notional = price * order.qty
            if notional > self.notional_cap:
                logger.warning(
                    "order_rejected_notional_cap",
                    symbol=symbol,
                    client_order_id=client_order_id,
                    notional=notional,
                    notional_cap=self.notional_cap
                )
                ORDERS_REJECTED.labels(reason="notional_cap").inc()
                return False

            # Passed all checks
            ORDERS_PASSED.inc()
            return True
            
        except json.JSONDecodeError:
            logger.error("order_rejected_malformed_price", symbol=symbol, client_order_id=client_order_id)
            ORDERS_REJECTED.labels(reason="malformed_price").inc()
            return False

