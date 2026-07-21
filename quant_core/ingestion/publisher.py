import asyncio
import json
from typing import Dict, Any, Optional

import structlog
from prometheus_client import Counter

from quant_core.models import Tick

logger = structlog.get_logger(__name__)

TICKS_PUBLISHED = Counter("ticks_published_total", "Total ticks published to Redis")

class RedisPublisher:
    """
    Publishes ticks to Redis.
    Uses SET last:{sym} <json> + PUBLISH ticks.{sym} <json>
    """
    def __init__(self, redis_client: Any):
        self.redis = redis_client

    async def publish(self, tick: Tick):
        """Publish a tick to Redis."""
        payload = tick.model_dump_json()
        symbol = tick.symbol
        
        # Pipeline or execute sequentially
        await self.redis.set(f"last:{symbol}", payload)
        await self.redis.publish(f"ticks.{symbol}", payload)
        TICKS_PUBLISHED.inc()
