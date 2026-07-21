from datetime import datetime
from quant_api.models import Tick, Bar, Order, Fill, Position, OrderSide, OrderType

def test_tick_creation():
    now = datetime.now()
    tick = Tick(symbol="AAPL", timestamp=now, price=150.0, volume=100.0)
    assert tick.symbol == "AAPL"
    assert tick.price == 150.0
    assert tick.volume == 100.0
    assert tick.timestamp == now

def test_bar_creation():
    now = datetime.now()
    bar = Bar(
        symbol="MSFT",
        timestamp=now,
        open=200.0,
        high=205.0,
        low=199.0,
        close=204.0,
        volume=1000.0
    )
    assert bar.symbol == "MSFT"
    assert bar.open == 200.0
    assert bar.high == 205.0
    assert bar.low == 199.0
    assert bar.close == 204.0
    assert bar.volume == 1000.0

def test_order_creation():
    order = Order(
        order_id="123",
        symbol="GOOG",
        side=OrderSide.BUY,
        order_type=OrderType.LIMIT,
        quantity=50.0,
        price=2800.0
    )
    assert order.order_id == "123"
    assert order.side == OrderSide.BUY
    assert order.order_type == OrderType.LIMIT
    assert order.price == 2800.0

def test_fill_creation():
    now = datetime.now()
    fill = Fill(
        fill_id="f1",
        order_id="123",
        symbol="GOOG",
        side=OrderSide.BUY,
        quantity=50.0,
        price=2800.0,
        timestamp=now
    )
    assert fill.fill_id == "f1"
    assert fill.order_id == "123"
    assert fill.quantity == 50.0

def test_position_creation():
    pos = Position(symbol="AAPL", quantity=100.0, average_price=145.0)
    assert pos.symbol == "AAPL"
    assert pos.quantity == 100.0
    assert pos.average_price == 145.0
