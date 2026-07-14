from abc import ABC, abstractmethod
from .context import Context
from .models import Tick, Bar, Fill

class BaseStrategy(ABC):
    """
    Abstract base class for all trading strategies.
    Strategies should inherit from this class and implement the required callbacks.
    """

    def __init__(self, context: Context):
        self.context = context

    @abstractmethod
    def on_start(self) -> None:
        """Called when the strategy is initialized and started."""
        pass

    @abstractmethod
    def on_market_data(self, data: Tick | Bar) -> None:
        """Called when new market data (Tick or Bar) arrives."""
        pass

    @abstractmethod
    def on_timer(self) -> None:
        """Called periodically based on a configured schedule."""
        pass

    @abstractmethod
    def on_fill(self, fill: Fill) -> None:
        """Called when an order is filled."""
        pass

    @abstractmethod
    def on_stop(self) -> None:
        """Called when the strategy is stopped or the system shuts down."""
        pass
