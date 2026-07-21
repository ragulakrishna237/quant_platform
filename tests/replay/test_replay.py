import json
import os
from datetime import datetime
from quant_platform.quant_api.models import Tick, Order, Position
from quant_platform.user_strategies.momentum_v1.strategy import MomentumStrategy
from quant_core.models import OrderRequest, Side

class ReplayContext:
    def __init__(self):
        self.orders = []

    def submit_order(self, order: Order):
        # Convert API Order to Core OrderRequest
        req = OrderRequest(
            symbol=order.symbol,
            side=Side(order.side.value),
            qty=order.quantity,
            client_order_id=order.order_id
        )
        self.orders.append(req)

    def current_position(self, symbol: str) -> Position:
        return Position(symbol=symbol, quantity=0, average_price=0.0)

def test_replay_golden():
    fixture_path = os.path.join(os.path.dirname(__file__), "fixtures", "ticks_day1.jsonl")
    context = ReplayContext()
    # threshold 0.05
    strategy = MomentumStrategy(context=context, symbol="AAPL", threshold=0.05)
    
    strategy.on_start()
    
    with open(fixture_path, "r") as f:
        for line in f:
            if not line.strip():
                continue
            data = json.loads(line)
            ts = datetime.fromisoformat(data["timestamp"].replace("Z", "+00:00"))
            tick = Tick(
                symbol=data["symbol"],
                price=data["price"],
                volume=data["volume"],
                timestamp=ts
            )
            strategy.on_market_data(tick)
            
    # AAPL ticks:
    # 1: 100.0
    # 2: 102.0 (change +2%)
    # 3: 108.0 (change from 102 to 108 is +5.88% > 5%) -> BUY
    # 4: 105.0 (change from 108 to 105 is -2.7% < 5%)
    # 5: 95.0  (change from 105 to 95 is -9.5% < -5%) -> SELL
    
    assert len(context.orders) == 2
    
    # Assert Exact order requests
    assert context.orders[0].symbol == "AAPL"
    assert context.orders[0].side == Side.BUY
    assert context.orders[0].qty == 100

    assert context.orders[1].symbol == "AAPL"
    assert context.orders[1].side == Side.SELL
    assert context.orders[1].qty == 100
    
    # "assert exact ordered list of OrderRequests out (byte-stable)"
    # A byte-stable comparison could be dumping the pydantic models to JSON with sorted keys.
    # We will freeze it to a golden output string and check it.
    output_json = []
    for order in context.orders:
        d = order.model_dump()
        # uuid is non-deterministic, mock it out or remove it for comparison
        # Actually MomentumStrategy uses str(uuid.uuid4()) for order_id which becomes client_order_id.
        d["client_order_id"] = "fixed-uuid"
        output_json.append(d)
        
    stable_json_str = json.dumps(output_json, sort_keys=True)
    expected_stable_json = json.dumps([
        {"client_order_id": "fixed-uuid", "qty": 100.0, "side": "BUY", "symbol": "AAPL"},
        {"client_order_id": "fixed-uuid", "qty": 100.0, "side": "SELL", "symbol": "AAPL"}
    ], sort_keys=True)
    
    assert stable_json_str == expected_stable_json
