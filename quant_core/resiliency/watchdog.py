import threading
import time
from typing import Callable
from quant_core.observability.logger import get_logger

logger = get_logger(__name__)

class Watchdog:
    """
    Monitors process health by expecting a heartbeat within a specified timeout.
    If the heartbeat is missed, an alert or callback is triggered.
    """
    def __init__(self, timeout_seconds: float = 10.0, on_failure: Callable = None, check_interval: float = 1.0):
        self.timeout_seconds = timeout_seconds
        self.check_interval = check_interval
        self.on_failure = on_failure
        self.last_heartbeat = time.time()
        self.is_running = False
        self._thread = None
        self._lock = threading.Lock()

    def start(self):
        """Start the watchdog monitoring thread."""
        with self._lock:
            if self.is_running:
                return
            self.is_running = True
            self.last_heartbeat = time.time()
            self._thread = threading.Thread(target=self._monitor, daemon=True)
            self._thread.start()
            logger.info("Watchdog started", timeout=self.timeout_seconds)

    def stop(self):
        """Stop the watchdog thread."""
        with self._lock:
            self.is_running = False
        
        if self._thread:
            self._thread.join(timeout=1.0)

    def heartbeat(self):
        """Record a successful heartbeat."""
        with self._lock:
            self.last_heartbeat = time.time()

    def _monitor(self):
        while self.is_running:
            time.sleep(self.check_interval)  # Check interval
            
            with self._lock:
                elapsed = time.time() - self.last_heartbeat
                if elapsed > self.timeout_seconds:
                    logger.error("Watchdog timeout! Missed heartbeat.", elapsed=elapsed)
                    if self.on_failure:
                        # Invoke callback outside lock, but we are a daemon thread so it's fine
                        try:
                            self.on_failure()
                        except Exception as e:
                            logger.error("Error in watchdog failure callback", error=str(e))
                    
                    # Reset to avoid continuous firing unless intended
                    self.last_heartbeat = time.time()
