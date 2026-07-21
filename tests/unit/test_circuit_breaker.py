import time
from quant_core.resiliency.circuit_breaker import CircuitBreaker

def test_circuit_breaker_initial_state():
    cb = CircuitBreaker(failure_threshold=3, recovery_timeout=0.1)
    assert cb.state == "CLOSED"
    assert cb.can_execute() is True

def test_circuit_breaker_trips_to_open():
    cb = CircuitBreaker(failure_threshold=2, recovery_timeout=0.1)
    
    cb.record_failure()
    assert cb.state == "CLOSED"
    assert cb.can_execute() is True
    
    cb.record_failure()
    assert cb.state == "OPEN"
    assert cb.can_execute() is False

def test_circuit_breaker_recovery_to_half_open():
    cb = CircuitBreaker(failure_threshold=1, recovery_timeout=0.1)
    
    cb.record_failure()
    assert cb.state == "OPEN"
    assert cb.can_execute() is False
    
    # Wait for recovery timeout
    time.sleep(0.15)
    
    # First check should transition to HALF_OPEN and allow execution
    assert cb.can_execute() is True
    assert cb.state == "HALF_OPEN"
    
    # Subsequent check while in HALF_OPEN should still allow the single test execution?
    # Wait, the implementation allows multiple executions in HALF_OPEN until success/failure
    # The code says: if state == HALF_OPEN: return True
    assert cb.can_execute() is True

def test_circuit_breaker_reset_to_closed():
    cb = CircuitBreaker(failure_threshold=1, recovery_timeout=0.1)
    
    cb.record_failure()
    assert cb.state == "OPEN"
    
    cb.record_success()
    assert cb.state == "CLOSED"
    assert cb.failure_count == 0
    assert cb.can_execute() is True
