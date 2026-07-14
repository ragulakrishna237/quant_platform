from typing import List, Dict, Protocol
from datetime import datetime
from .models import Order, Position, Bar, Tick

class Context(Protocol):
    """
    The Context provides the strategy with access to platform services
    such as historical data, order submission, and current portfolio state.
    This acts as the interface for Dependency Injection (IoC).
    """

    def history(self, symbol: str, start: datetime, end: datetime) -> List[Bar]:
        """Fetch historical market data."""
        ...

    def submit_order(self, order: Order) -> str:
        """
        Submit an order to the execution engine.
        Returns the order ID.
        """
        ...

    def current_position(self, symbol: str) -> Position:
        """Get the current position for a given symbol."""
        ...

    def get_all_positions(self) -> Dict[str, Position]:
        """Get all current positions."""
        ...
