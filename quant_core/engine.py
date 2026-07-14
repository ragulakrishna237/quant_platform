import signal
import sys
import time
from typing import Any
from quant_core.observability.logger import setup_logging, get_logger
from quant_core.observability.metrics import ACTIVE_STRATEGIES, record_trade, record_error
from quant_core.resiliency.watchdog import Watchdog
from quant_core.lifecycle.health import start_health_server, set_ready
from quant_api.strategy import Strategy
from quant_api.context import ExecutionContext
from quant_api.models import TickData

logger = get_logger(__name__)

class TradingEngine:
    """
    Main entrypoint for the trading platform.
    Initializes observability, resiliency, and runs the strategy loop.
    """
    def __init__(self, strategy: Strategy):
        self.strategy = strategy
        self.running = False
        self.watchdog = Watchdog(timeout_seconds=5.0, on_failure=self._on_watchdog_failure)
        
        # Setup graceful shutdown handlers
        signal.signal(signal.SIGINT, self.handle_shutdown)
        signal.signal(signal.SIGTERM, self.handle_shutdown)

    def handle_shutdown(self, signum, frame):
        logger.info("Shutdown signal received", signal=signum)
        self.running = False
        set_ready(False)

    def _on_watchdog_failure(self):
        logger.error("Engine watchdog failure detected! Emergency shutdown initiated.")
        record_error("engine_watchdog", "timeout")
        self.running = False
        set_ready(False)

    def run(self):
        """Start the engine event loop."""
        setup_logging()
        logger.info("Initializing Trading Engine", strategy=self.strategy.__class__.__name__)
        
        # Start lifecycle health server
        start_health_server(port=8080)
        
        # Initialize strategy
        context = ExecutionContext()
        try:
            self.strategy.initialize(context)
        except Exception as e:
            logger.exception("Failed to initialize strategy", error=str(e))
            sys.exit(1)
            
        ACTIVE_STRATEGIES.inc()
        set_ready(True)
        self.watchdog.start()
        self.running = True

        logger.info("Engine running...")
        
        try:
            self._event_loop(context)
        except Exception as e:
            logger.exception("Fatal error in event loop", error=str(e))
            record_error("engine_loop", type(e).__name__)
        finally:
            self._cleanup()

    def _event_loop(self, context: ExecutionContext):
        """Simulate an event loop pumping data to the strategy."""
        import random
        symbols = ["AAPL", "GOOG", "MSFT"]
        
        while self.running:
            # Simulate fetching a tick
            tick = TickData(
                symbol=random.choice(symbols),
                price=random.uniform(100.0, 200.0),
                volume=random.randint(10, 1000),
                timestamp=time.time()
            )
            
            # Watchdog heartbeat
            self.watchdog.heartbeat()
            
            try:
                self.strategy.on_tick(context, tick)
            except Exception as e:
                logger.error("Strategy error processing tick", error=str(e))
                record_error("strategy", type(e).__name__)
                
            # Simulate work / delay
            time.sleep(1.0)
            
    def _cleanup(self):
        logger.info("Cleaning up resources...")
        set_ready(False)
        self.watchdog.stop()
        ACTIVE_STRATEGIES.dec()
        logger.info("Engine shutdown complete.")
        
# For testing directly
if __name__ == "__main__":
    from quant_platform.user_strategies.momentum_v1.strategy import MomentumStrategy
    engine = TradingEngine(MomentumStrategy())
    engine.run()
