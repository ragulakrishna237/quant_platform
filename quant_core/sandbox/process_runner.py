import multiprocessing as mp
import queue
import structlog
from typing import Type, Optional, List, Dict
from datetime import datetime

from .limits import set_resource_limits
from quant_api.strategy import BaseStrategy
from quant_api.context import Context
from quant_api.models import Order, Tick, Bar, Fill, Position

logger = structlog.get_logger(__name__)

class ProcessContextWrapper:
    """
    Wraps the original Context to intercept order submissions
    and route them through the multiprocessing queue.
    """
    def __init__(self, original_context: Context, order_queue: mp.Queue):
        self.original_context = original_context
        self.order_queue = order_queue

    def history(self, symbol: str, start: datetime, end: datetime) -> List[Bar]:
        return self.original_context.history(symbol, start, end)

    def submit_order(self, order: Order) -> str:
        self.order_queue.put(order)
        return order.order_id

    def current_position(self, symbol: str) -> Position:
        return self.original_context.current_position(symbol)

    def get_all_positions(self) -> Dict[str, Position]:
        return self.original_context.get_all_positions()


class StrategyProcessRunner:
    """
    Runs a trading strategy in an isolated process.
    Provides queues for market data in and orders out.
    """
    def __init__(
        self,
        strategy_class: Type[BaseStrategy],
        context: Context,
        max_memory_mb: int = 1024,
        max_cpu_time_sec: int = 3600,
    ):
        self.strategy_class = strategy_class
        self.context = context
        self.max_memory_mb = max_memory_mb
        self.max_cpu_time_sec = max_cpu_time_sec
        
        self.market_data_queue = mp.Queue()
        self.order_queue = mp.Queue()
        self._process: Optional[mp.Process] = None
        self._stop_event = mp.Event()

    def start(self):
        self._process = mp.Process(
            target=self._run,
            args=(
                self.strategy_class,
                self.context,
                self.market_data_queue,
                self.order_queue,
                self._stop_event,
                self.max_memory_mb,
                self.max_cpu_time_sec
            )
        )
        self._process.start()
        logger.info("Strategy process started", pid=self._process.pid)

    def stop(self):
        if self._process and self._process.is_alive():
            logger.info("Stopping strategy process", pid=self._process.pid)
            self._stop_event.set()
            self._process.join(timeout=5)
            if self._process.is_alive():
                logger.warning("Strategy process did not stop gracefully, terminating", pid=self._process.pid)
                self._process.terminate()
                self._process.join()

    def send_market_data(self, data: Tick | Bar):
        self.market_data_queue.put(data)

    def send_fill(self, fill: Fill):
        self.market_data_queue.put(fill)

    def get_order(self, timeout: float = 0.1) -> Optional[Order]:
        try:
            return self.order_queue.get(timeout=timeout)
        except queue.Empty:
            return None

    @staticmethod
    def _run(
        strategy_class: Type[BaseStrategy],
        context: Context,
        market_data_queue: mp.Queue,
        order_queue: mp.Queue,
        stop_event: mp.Event,
        max_memory_mb: int,
        max_cpu_time_sec: int
    ):
        # Set resource limits for this process
        set_resource_limits(max_memory_mb, max_cpu_time_sec)
        
        logger.info("Initializing strategy in isolated process")
        
        # Wrap context to intercept orders
        wrapped_context = ProcessContextWrapper(context, order_queue)
        
        try:
            strategy = strategy_class(wrapped_context)
            strategy.on_start()
            
            # Strategy loop
            while not stop_event.is_set():
                try:
                    # Wait for data with a timeout to allow checking stop_event
                    data = market_data_queue.get(timeout=0.1)
                    
                    if isinstance(data, (Tick, Bar)):
                        strategy.on_market_data(data)
                    elif isinstance(data, Fill):
                        strategy.on_fill(data)
                        
                except queue.Empty:
                    # No data, we could call on_timer here if we had a schedule
                    pass
                    
        except Exception as e:
            logger.exception("Strategy process encountered an error", error=str(e))
        finally:
            logger.info("Stopping strategy")
            try:
                strategy.on_stop()
            except Exception as e:
                logger.exception("Error during strategy on_stop", error=str(e))
