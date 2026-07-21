import time
from typing import Dict, Optional

import structlog
from prometheus_client import Counter

from quant_core.models import Tick, TickQuality

logger = structlog.get_logger(__name__)

TICKS_REJECTED = Counter("ticks_rejected_total", "Total ticks rejected by quality gate", ["reason"])
TICKS_PASSED = Counter("ticks_passed_total", "Total ticks passed quality gate")

class QualityGate:
    """
    Gates ticks based on quality rules.
    Rules in order:
    1. price <= 0 -> SUSPECT-reject
    2. |Δprice| > X% vs last -> SUSPECT-reject
    3. ts_event older than N s -> stale-reject
    """
    def __init__(self, max_price_change_pct: float = 0.10, max_stale_s: float = 5.0):
        self.max_price_change_pct = max_price_change_pct
        self.max_stale_s = max_stale_s
        self._last_prices: Dict[str, float] = {}

    def check_tick(self, tick: Tick) -> Optional[Tick]:
        """
        Check tick quality. Returns the tick if it passes, otherwise None.
        Modifies tick.quality to SUSPECT if it fails price checks, but we reject it anyway.
        """
        # 1. Price <= 0
        if tick.price <= 0:
            self._reject(tick, "price_zero_or_negative")
            return None

        # 2. |Δprice| > X% vs last
        last_price = self._last_prices.get(tick.symbol)
        if last_price is not None:
            price_change_pct = abs(tick.price - last_price) / last_price
            if price_change_pct > self.max_price_change_pct:
                self._reject(tick, "price_jump")
                return None

        # 3. ts_event older than N s
        # Assuming ts_event is in nanoseconds
        now_ns = time.time_ns()
        age_s = (now_ns - tick.ts_event) / 1e9
        if age_s > self.max_stale_s:
            self._reject(tick, "stale")
            return None

        # Passed all gates
        self._last_prices[tick.symbol] = tick.price
        TICKS_PASSED.inc()
        return tick

    def _reject(self, tick: Tick, reason: str):
        tick.quality = TickQuality.SUSPECT
        TICKS_REJECTED.labels(reason=reason).inc()
        # Audit log line with full payload + reason
        logger.warning(
            "tick_rejected",
            reason=reason,
            payload=tick.model_dump()
        )
