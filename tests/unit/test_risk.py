import pytest
import json
import time
from unittest.mock import AsyncMock

from quant_core.models import OrderRequest, Side
from quant_core.services.risk import RiskService

@pytest.mark.asyncio
async def test_risk_service():
    redis_mock = AsyncMock()
    risk = RiskService(redis_mock, max_stale_s=5.0, notional_cap=100000.0)
    
    order = OrderRequest(symbol="BTC", side=Side.BUY, qty=1.0, client_order_id="123")
    
    # 1. No price in Redis
    redis_mock.get.return_value = None
    assert await risk.check_order(order) == False
    
    # 2. Malformed price
    redis_mock.get.return_value = b"not json"
    assert await risk.check_order(order) == False
    
    # 3. Missing ts_recv
    redis_mock.get.return_value = json.dumps({"price": 50000.0}).encode()
    assert await risk.check_order(order) == False
    
    # 4. Stale price
    stale_ns = time.time_ns() - int(10e9) # 10 seconds ago
    redis_mock.get.return_value = json.dumps({"price": 50000.0, "ts_recv": stale_ns}).encode()
    assert await risk.check_order(order) == False
    
    # 5. Good price
    fresh_ns = time.time_ns() - int(1e9) # 1 second ago
    redis_mock.get.return_value = json.dumps({"price": 50000.0, "ts_recv": fresh_ns}).encode()
    assert await risk.check_order(order) == True

@pytest.mark.asyncio
async def test_risk_service_notional_cap():
    redis_mock = AsyncMock()
    risk = RiskService(redis_mock, max_stale_s=5.0, notional_cap=100000.0)
    
    fresh_ns = time.time_ns() - int(1e9) # 1 second ago
    redis_mock.get.return_value = json.dumps({"price": 50000.0, "ts_recv": fresh_ns}).encode()
    
    # Notional exactly equal to cap
    order_exact = OrderRequest(symbol="BTC", side=Side.BUY, qty=2.0, client_order_id="123")
    assert await risk.check_order(order_exact) == True
    
    # Notional just below cap
    order_below = OrderRequest(symbol="BTC", side=Side.BUY, qty=1.999999, client_order_id="124")
    assert await risk.check_order(order_below) == True
    
    # Notional just above cap
    order_above = OrderRequest(symbol="BTC", side=Side.BUY, qty=2.000001, client_order_id="125")
    assert await risk.check_order(order_above) == False

    # Notional way above cap
    order_way_above = OrderRequest(symbol="BTC", side=Side.BUY, qty=3.0, client_order_id="126")
    assert await risk.check_order(order_way_above) == False

@pytest.mark.asyncio
async def test_risk_service_kill_switch():
    redis_mock = AsyncMock()
    risk = RiskService(redis_mock, max_stale_s=5.0, notional_cap=100000.0)
    risk.set_kill_switch(True)
    
    order = OrderRequest(symbol="BTC", side=Side.BUY, qty=1.0, client_order_id="123")
    
    fresh_ns = time.time_ns() - int(1e9)
    redis_mock.get.return_value = json.dumps({"price": 50000.0, "ts_recv": fresh_ns}).encode()
    
    assert await risk.check_order(order) == False

