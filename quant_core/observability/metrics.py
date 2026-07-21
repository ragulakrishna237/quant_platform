from prometheus_client import Counter, Histogram, Gauge, REGISTRY

# Define standard metrics
TRADE_COUNTER = Counter(
    'quant_trades_total',
    'Total number of trades executed',
    ['strategy', 'symbol', 'side']
)

ERROR_COUNTER = Counter(
    'quant_errors_total',
    'Total number of errors encountered',
    ['component', 'error_type']
)

RECON_BREAKS_TOTAL = Counter(
    'recon_breaks_total',
    'Total number of reconciliation breaks detected',
    ['strategy_id', 'symbol']
)

LATENCY_HISTOGRAM = Histogram(
    'quant_operation_latency_seconds',
    'Latency of operations in seconds',
    ['operation'],
    buckets=(0.001, 0.005, 0.01, 0.05, 0.1, 0.5, 1.0, 5.0, float("inf"))
)

ACTIVE_STRATEGIES = Gauge(
    'quant_active_strategies',
    'Number of currently active strategies'
)

def record_trade(strategy: str, symbol: str, side: str):
    """Record a completed trade."""
    TRADE_COUNTER.labels(strategy=strategy, symbol=symbol, side=side).inc()

def record_error(component: str, error_type: str):
    """Record an error occurrence."""
    ERROR_COUNTER.labels(component=component, error_type=error_type).inc()

def get_registry():
    """Return the global prometheus registry."""
    return REGISTRY
