import pytest
from unittest.mock import AsyncMock, patch, MagicMock
from httpx import Response, RequestError, HTTPStatusError, Request
import asyncio

from quant_core.services.oms_client import OmsClient, BrokerUnavailableError, OmsServerError, OmsClientError
from quant_core.models import OrderRequest, Side, OrderAck, OrderStatus
from quant_core.resiliency.circuit_breaker import CircuitBreaker

@pytest.fixture
def circuit_breaker():
    return CircuitBreaker(failure_threshold=5, recovery_timeout=0.1)

@pytest.fixture
def oms_client(circuit_breaker):
    return OmsClient("http://mock-oms", circuit_breaker=circuit_breaker)

@pytest.fixture
def order_request():
    return OrderRequest(symbol="AAPL", side=Side.BUY, qty=10, client_order_id="strat:1")

@pytest.mark.asyncio
async def test_submit_order_success(oms_client, order_request):
    mock_post = AsyncMock()
    mock_post.return_value = Response(
        200, 
        json={"order_id": "123", "client_order_id": "strat:1", "status": "NEW"}
    )
    oms_client.client.post = mock_post

    ack = await oms_client.submit_order(order_request)

    assert ack.order_id == "123"
    assert ack.status == OrderStatus.NEW
    assert oms_client.circuit_breaker.state == "CLOSED"

@pytest.mark.asyncio
async def test_submit_order_5xx_retries_and_trips_circuit_breaker(oms_client, order_request):
    mock_post = AsyncMock()
    mock_post.return_value = Response(500)
    oms_client.client.post = mock_post

    # Should retry 5 times, then raise BrokerUnavailableError
    with pytest.raises(BrokerUnavailableError):
        await oms_client.submit_order(order_request)

    assert mock_post.call_count == 5
    assert oms_client.circuit_breaker.failure_count == 1  # 1 submit_order failure

@pytest.mark.asyncio
async def test_submit_order_4xx_no_retry_no_cb_trip(oms_client, order_request):
    mock_post = AsyncMock()
    mock_post.return_value = Response(400, text="Bad request")
    oms_client.client.post = mock_post

    with pytest.raises(OmsClientError):
        await oms_client.submit_order(order_request)

    # 4xx means no retries at the tenacity level
    assert mock_post.call_count == 1
    # Circuit breaker should NOT be tripped for 4xx errors
    assert oms_client.circuit_breaker.failure_count == 0

@pytest.mark.asyncio
async def test_circuit_breaker_open_blocks_requests(oms_client, order_request):
    # Manually trip circuit breaker
    oms_client.circuit_breaker.state = "OPEN"
    
    with pytest.raises(BrokerUnavailableError, match="Broker is currently unavailable"):
        await oms_client.submit_order(order_request)

@pytest.mark.asyncio
async def test_poll_until_terminal(oms_client):
    mock_get = AsyncMock()
    # First response: NEW
    resp_new = Response(200, json={"order_id": "123", "client_order_id": "strat:1", "status": "NEW"})
    # Second response: FILLED
    resp_filled = Response(200, json={
        "order_id": "123", 
        "client_order_id": "strat:1", 
        "status": "FILLED", 
        "symbol": "AAPL",
        "side": "BUY",
        "price": 150.0, 
        "qty": 10
    })
    
    mock_get.side_effect = [resp_new, resp_filled]
    oms_client.client.get = mock_get

    ack = await oms_client.poll_until_terminal("123", poll_interval=0.01)
    
    assert ack.status == OrderStatus.FILLED
    assert ack.price == 150.0
    assert ack.qty == 10.0
    assert mock_get.call_count == 2

@pytest.mark.asyncio
async def test_monitor_and_dispatch(oms_client):
    mock_get = AsyncMock()
    resp_filled = Response(200, json={
        "order_id": "123", 
        "client_order_id": "strat:1", 
        "status": "FILLED", 
        "symbol": "AAPL",
        "side": "BUY",
        "price": 150.0, 
        "qty": 10
    })
    mock_get.return_value = resp_filled
    oms_client.client.get = mock_get
    
    mock_strategy = MagicMock()
    
    await oms_client.monitor_and_dispatch("123", mock_strategy, poll_interval=0.01)
    
    mock_strategy.on_fill.assert_called_once()
    fill = mock_strategy.on_fill.call_args[0][0]
    assert fill.order_id == "123"
    assert fill.price == 150.0
    assert fill.quantity == 10.0
    assert fill.symbol == "AAPL"

