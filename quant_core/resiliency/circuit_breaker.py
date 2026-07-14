from typing import Callable, Any
from tenacity import retry, stop_after_attempt, wait_exponential, retry_if_exception_type
from quant_core.observability.logger import get_logger

logger = get_logger(__name__)

def on_retry_error(retry_state):
    """Callback when a retry occurs."""
    logger.warning(
        "Retrying operation",
        attempt=retry_state.attempt_number,
        exception=str(retry_state.outcome.exception())
    )

def broker_retry(
    exceptions: tuple = (Exception,),
    max_attempts: int = 5,
    multiplier: int = 1,
    min_wait: int = 2,
    max_wait: int = 10
) -> Callable:
    """
    A circuit breaker / retry decorator for broker operations.
    Uses exponential backoff.
    """
    return retry(
        retry=retry_if_exception_type(exceptions),
        stop=stop_after_attempt(max_attempts),
        wait=wait_exponential(multiplier=multiplier, min=min_wait, max=max_wait),
        before_sleep=on_retry_error,
        reraise=True
    )

class CircuitBreaker:
    """
    A simple custom circuit breaker state machine.
    State can be 'CLOSED' (normal), 'OPEN' (failing, block calls), 'HALF_OPEN' (testing).
    """
    def __init__(self, failure_threshold: int = 5, recovery_timeout: float = 30.0):
        self.failure_threshold = failure_threshold
        self.recovery_timeout = recovery_timeout
        self.failure_count = 0
        self.state = "CLOSED"
        import time
        self.last_failure_time = 0.0

    def record_failure(self):
        import time
        self.failure_count += 1
        self.last_failure_time = time.time()
        if self.failure_count >= self.failure_threshold:
            self.state = "OPEN"
            logger.error("Circuit breaker tripped to OPEN state")

    def record_success(self):
        if self.state != "CLOSED":
            logger.info("Circuit breaker reset to CLOSED state")
        self.failure_count = 0
        self.state = "CLOSED"

    def can_execute(self) -> bool:
        if self.state == "CLOSED":
            return True
        
        import time
        if self.state == "OPEN":
            if time.time() - self.last_failure_time > self.recovery_timeout:
                self.state = "HALF_OPEN"
                logger.info("Circuit breaker transitioning to HALF_OPEN state")
                return True
            return False
            
        if self.state == "HALF_OPEN":
            # Only allow one execution in half-open state, it needs to succeed to close
            return True
        return False
