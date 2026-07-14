import uuid
from typing import Optional
from quant_platform.quant_api import BaseStrategy, Context, Tick, Bar, Fill, Order, OrderSide, OrderType

class MomentumStrategy(BaseStrategy):
    """
    A simple momentum strategy implementation for demonstration.
    """

    def __init__(self, context: Context, symbol: str = "AAPL", threshold: float = 0.05):
        super().__init__(context)
        self.symbol = symbol
        self.threshold = threshold
        self.last_price: Optional[float] = None

    def on_start(self) -> None:
        print(f"Starting MomentumStrategy for {self.symbol} with threshold {self.threshold}")

    def on_market_data(self, data: Tick | Bar) -> None:
        if data.symbol != self.symbol:
            return

        current_price = data.close if isinstance(data, Bar) else data.price

        if self.last_price is not None:
            price_change = (current_price - self.last_price) / self.last_price
            
            # Simple momentum logic
            if price_change > self.threshold:
                order = Order(
                    order_id=str(uuid.uuid4()),
                    symbol=self.symbol,
                    side=OrderSide.BUY,
                    order_type=OrderType.MARKET,
                    quantity=100
                )
                self.context.submit_order(order)
                print(f"Momentum BUY triggered at {current_price}")
            elif price_change < -self.threshold:
                order = Order(
                    order_id=str(uuid.uuid4()),
                    symbol=self.symbol,
                    side=OrderSide.SELL,
                    order_type=OrderType.MARKET,
                    quantity=100
                )
                self.context.submit_order(order)
                print(f"Momentum SELL triggered at {current_price}")

        self.last_price = current_price

    def on_timer(self) -> None:
        position = self.context.current_position(self.symbol)
        print(f"Current position for {self.symbol}: {position.quantity} @ {position.average_price}")

    def on_fill(self, fill: Fill) -> None:
        print(f"Order filled: {fill.side.value} {fill.quantity} {fill.symbol} @ {fill.price}")

    def on_stop(self) -> None:
        print("Stopping MomentumStrategy")
