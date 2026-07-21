import asyncio
from typing import Dict, List, Optional, Callable, Awaitable

import structlog
from prometheus_client import Counter

from quant_core.models import Tick, TickQuality

logger = structlog.get_logger(__name__)

GAPS_DETECTED = Counter("gaps_detected_total", "Total sequence gaps detected")
GAPS_HEALED = Counter("gaps_healed_total", "Total sequence gaps healed")
SNAPSHOT_RESYNCS = Counter("snapshot_resyncs_total", "Total snapshot resyncs due to too-old replay")

class BackfillManager:
    """
    Handles sequence gaps and replaying ticks.
    """
    def __init__(
        self, 
        replay_client: Callable[[str, int], Awaitable[Optional[List[dict]]]],
        snapshot_client: Callable[[str], Awaitable[Optional[dict]]],
        normalizer: Callable[[dict], Optional[Tick]]
    ):
        self.replay_client = replay_client
        self.snapshot_client = snapshot_client
        self.normalizer = normalizer
        self._last_seq: Dict[str, int] = {}
        self._backfilling: Dict[str, bool] = {}

    async def process_tick(self, tick: Tick) -> List[Tick]:
        """
        Process a tick, detecting sequence gaps and triggering backfill if necessary.
        Returns a list of ticks (backfilled ticks + the current tick).
        """
        symbol = tick.symbol
        current_seq = tick.seq
        last_seq = self._last_seq.get(symbol)

        if last_seq is None:
            # First tick for this symbol
            self._last_seq[symbol] = current_seq
            return [tick]

        if current_seq <= last_seq:
            # Out of order or duplicate, ignore
            logger.debug("ignoring_old_seq", symbol=symbol, seq=current_seq, last_seq=last_seq)
            return []

        if current_seq == last_seq + 1:
            # In order
            self._last_seq[symbol] = current_seq
            return [tick]

        # Gap detected
        GAPS_DETECTED.inc()
        logger.warning("seq_gap_detected", symbol=symbol, expected=last_seq + 1, received=current_seq)
        
        if self._backfilling.get(symbol, False):
            # Already backfilling, drop this tick or queue it.
            # For simplicity, we'll drop it and let the backfill catch up.
            return []

        self._backfilling[symbol] = True
        try:
            return await self._do_backfill(symbol, last_seq, tick)
        finally:
            self._backfilling[symbol] = False

    async def _do_backfill(self, symbol: str, from_seq: int, current_tick: Tick) -> List[Tick]:
        """Perform the actual backfill logic."""
        # Call replay endpoint
        replay_data = await self.replay_client(symbol, from_seq)
        
        if replay_data is None:
            # Replay says too-old, need snapshot resync
            logger.warning("replay_too_old_resyncing", symbol=symbol)
            SNAPSHOT_RESYNCS.inc()
            snapshot_data = await self.snapshot_client(symbol)
            if snapshot_data:
                snap_tick = self.normalizer(snapshot_data)
                if snap_tick:
                    snap_tick.quality = TickQuality.BACKFILLED
                    self._last_seq[symbol] = snap_tick.seq
                    GAPS_HEALED.inc()
                    return [snap_tick]
            return []

        # Process replayed ticks
        backfilled_ticks = []
        for raw_tick in replay_data:
            bt = self.normalizer(raw_tick)
            if bt:
                bt.quality = TickQuality.BACKFILLED
                backfilled_ticks.append(bt)
                self._last_seq[symbol] = bt.seq
                
        GAPS_HEALED.inc()
        
        # Finally, append the current tick if it's still ahead
        if current_tick.seq > self._last_seq[symbol]:
            backfilled_ticks.append(current_tick)
            self._last_seq[symbol] = current_tick.seq
            
        return backfilled_ticks
