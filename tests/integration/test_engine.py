import time
import threading
import multiprocessing as mp
from quant_core.engine import TradingEngine
from quant_api.strategy import BaseStrategy
from quant_api.context import Context
from quant_api.models import Tick, Bar, Fill

class DummyContext(Context):
    def __init__(self, initialized_val, ticks_val):
        self.initialized_val = initialized_val
        self.ticks_val = ticks_val

class DummyStrategy(BaseStrategy):
    def __init__(self, context: DummyContext):
        super().__init__(context)

    def on_start(self):
        if hasattr(self.context, 'initialized_val'):
            self.context.initialized_val.value = True

    def on_market_data(self, data: Tick | Bar):
        if hasattr(self.context, 'ticks_val'):
            with self.context.ticks_val.get_lock():
                self.context.ticks_val.value += 1

    def on_timer(self):
        pass

    def on_fill(self, fill: Fill):
        pass

    def on_stop(self):
        pass

    def initialize(self, context: DummyContext):
        if hasattr(self.context, 'initialized_val'):
            self.context.initialized_val.value = True

    def on_tick(self, context: DummyContext, tick: Tick):
        if hasattr(self.context, 'ticks_val'):
            with self.context.ticks_val.get_lock():
                self.context.ticks_val.value += 1

def test_engine_runs_dummy_strategy():
    # Create shared state
    initialized_val = mp.Value('b', False)
    ticks_val = mp.Value('i', 0)
    
    context = DummyContext(initialized_val, ticks_val)
    strategy = DummyStrategy(context)
    engine = TradingEngine(strategy)
    
    # Override engine's context with our dummy context so it gets passed to the runner
    # We updated engine.py to use strategy.context if available.
    
    def run_engine():
        engine.run()
        
    t = threading.Thread(target=run_engine)
    t.start()
    
    time.sleep(2.5)
    
    engine.running = False
    t.join(timeout=2.0)
    
    assert _shared_initialized.value is True
    assert _shared_ticks_received.value >= 2

if __name__ == "__main__":
    test_engine_runs_dummy_strategy()
    print("Test passed!")

