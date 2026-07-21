import signal
import sys
import time
from typing import Any
from quant_core.observability.logger import setup_logging, get_logger
from quant_core.observability.metrics import ACTIVE_STRATEGIES, record_trade, record_error
from quant_core.resiliency.watchdog import Watchdog
from quant_core.lifecycle.health import start_health_server, set_ready
from quant_api.strategy import BaseStrategy
from quant_api.context import Context
from quant_api.models import Tick

logger = get_logger(__name__)

class TradingEngine:
    """
    Main entrypoint for the trading platform.
    Initializes observability, resiliency, and runs the strategy loop.
    """
    def __init__(self, strategy: BaseStrategy):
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
        context = getattr(self.strategy, 'context', None)
        if context is None:
            class _DummyContext:
                pass
            context = _DummyContext() # Stub for testing since ExecutionContext doesn't exist yet
        
        from quant_core.sandbox.process_runner import StrategyProcessRunner
        self.runner = StrategyProcessRunner(self.strategy.__class__, context)
        self.runner.start()
            
        ACTIVE_STRATEGIES.inc()
        set_ready(True)
        self.watchdog.start()
        self.running = True

        logger.info("Engine running...")
        
        try:
            import asyncio
            asyncio.run(self._async_event_loop(self.runner))
        except Exception as e:
            logger.exception("Fatal error in event loop", error=str(e))
            record_error("engine_loop", type(e).__name__)
        finally:
            self._cleanup()

    async def _async_event_loop(self, runner):
        """Simulate an event loop pumping data to the strategy."""
        import random
        import asyncio
        from quant_core.services.oms_client import OmsClient
        from quant_core.models import OrderRequest

        symbols = ["AAPL", "GOOG", "MSFT"]
        oms_client = OmsClient(base_url="http://localhost:8080") # Dummy URL for now
        
        while self.running:
            # Simulate fetching a tick
            import datetime
            tick = Tick(
                symbol=random.choice(symbols),
                price=random.uniform(100.0, 200.0),
                volume=random.randint(10, 1000),
                timestamp=datetime.datetime.now()
            )
            
            # Watchdog heartbeat
            self.watchdog.heartbeat()
            
            try:
                runner.send_market_data(tick)
            except Exception as e:
                logger.error("Strategy error processing tick", error=str(e))
                record_error("strategy", type(e).__name__)
                
            # Poll order queue
            order = runner.get_order(timeout=0.1)
            if order:
                try:
                    # Convert quant_api.models.Order to quant_core.models.OrderRequest
                    # We assume they are compatible or we need to map them.
                    # Let's map it.
                    from quant_core.models import Side
                    side_map = {"BUY": Side.BUY, "SELL": Side.SELL}
                    
                    order_req = OrderRequest(
                        client_order_id=order.order_id,
                        symbol=order.symbol,
                        side=side_map.get(order.side.value, Side.BUY),
                        qty=order.quantity
                    )
                    await oms_client.submit_order(order_req)
                except Exception as e:
                    logger.error("Error submitting order to OMS", error=str(e))
                
            # Simulate work / delay
            await asyncio.sleep(0.9) # 0.9 + 0.1 timeout = 1.0s loop

    def _cleanup(self):
        logger.info("Cleaning up resources...")
        set_ready(False)
        self.watchdog.stop()
        if hasattr(self, 'runner'):
            self.runner.stop()
        ACTIVE_STRATEGIES.dec()
        logger.info("Engine shutdown complete.")
        
# For testing directly
if __name__ == "__main__":
    from quant_platform.user_strategies.momentum_v1.strategy import MomentumStrategy
    engine = TradingEngine(MomentumStrategy())
    engine.run()
