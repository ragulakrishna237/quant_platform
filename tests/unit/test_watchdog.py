import time
import pytest
from quant_core.resiliency.watchdog import Watchdog

def test_watchdog_starts_and_stops():
    wd = Watchdog(timeout_seconds=0.5, check_interval=0.1)
    assert not wd.is_running
    
    wd.start()
    assert wd.is_running
    
    wd.stop()
    assert not wd.is_running

def test_watchdog_heartbeat_prevents_failure():
    failure_triggered = False
    def on_failure():
        nonlocal failure_triggered
        failure_triggered = True

    wd = Watchdog(timeout_seconds=0.3, on_failure=on_failure, check_interval=0.1)
    wd.start()
    
    for _ in range(3):
        time.sleep(0.1)
        wd.heartbeat()
        
    wd.stop()
    assert not failure_triggered

def test_watchdog_timeout_triggers_failure():
    failure_triggered = False
    def on_failure():
        nonlocal failure_triggered
        failure_triggered = True

    wd = Watchdog(timeout_seconds=0.2, on_failure=on_failure, check_interval=0.1)
    wd.start()
    
    # Wait longer than the timeout and the check interval
    time.sleep(0.4)
    
    wd.stop()
    assert failure_triggered
