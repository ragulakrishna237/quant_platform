import asyncio
from typing import Dict, Any, Optional

import structlog
from prometheus_client import Counter

from quant_core.models import Tick
from quant_core.ingestion.publisher import RedisPublisher

logger = structlog.get_logger(__name__)

TICKS_CONFLATED = Counter("ticks_conflated_total", "Total ticks conflated due to full queue")

class DataRouter:
    """
    Consumes ticks via a bounded asyncio.Queue.
    On full -> conflate (keep latest per symbol).
    """
    def __init__(self, publisher: RedisPublisher, maxsize: int = 1000):
        self.publisher = publisher
        self.queue: asyncio.Queue[Tick] = asyncio.Queue(maxsize=maxsize)
        self._conflation_buffer: Dict[str, Tick] = {}
        self._task: Optional[asyncio.Task] = None
        self._stop_event = asyncio.Event()

    async def start(self):
        self._stop_event.clear()
        self._task = asyncio.create_task(self._run_loop())

    async def stop(self):
        self._stop_event.set()
        if self._task:
            self._task.cancel()

    def route_tick(self, tick: Tick):
        """Route a tick to the queue, conflating if full."""
        try:
            self.queue.put_nowait(tick)
        except asyncio.QueueFull:
            # Conflate: keep latest per symbol
            self._conflation_buffer[tick.symbol] = tick
            TICKS_CONFLATED.inc()
            logger.debug("tick_conflated", symbol=tick.symbol, seq=tick.seq)

    async def _run_loop(self):
        while not self._stop_event.is_set():
            try:
                # First, drain conflation buffer if any
                if self._conflation_buffer:
                    # Take a snapshot and clear
                    to_publish = list(self._conflation_buffer.values())
                    self._conflation_buffer.clear()
                    
                    for t in to_publish:
                        await self.publisher.publish(t)
                
                # Then wait for next tick in queue
                tick = await asyncio.wait_for(self.queue.get(), timeout=0.1)
                await self.publisher.publish(tick)
                self.queue.task_done()
                
            except asyncio.TimeoutError:
                continue
            except asyncio.CancelledError:
                break
            except Exception as e:
                logger.error("router_error", error=str(e))
                await asyncio.sleep(1)
