import asyncio
import structlog
from typing import Dict

from quant_core.services.oms_client import OmsClient
from quant_core.control_plane.api import ControlPlaneAPI
from quant_core.observability.metrics import RECON_BREAKS_TOTAL
from quant_api.context import Context

logger = structlog.get_logger(__name__)

class ReconciliationService:
    """
    Periodically checks OMS positions against the platform's internal position state.
    Alerts and optionally quarantines the strategy on breaks.
    """
    def __init__(
        self,
        oms_client: OmsClient,
        context: Context,
        control_plane: ControlPlaneAPI,
        strategy_id: str,
        interval_seconds: float = 60.0,
        auto_quarantine: bool = False
    ):
        self.oms_client = oms_client
        self.context = context
        self.control_plane = control_plane
        self.strategy_id = strategy_id
        self.interval_seconds = interval_seconds
        self.auto_quarantine = auto_quarantine
        self._running = False
        self._task = None

    def start(self):
        if self._running:
            return
        self._running = True
        self._task = asyncio.create_task(self._run_loop())
        logger.info("reconciliation_started", interval_seconds=self.interval_seconds, auto_quarantine=self.auto_quarantine)

    async def stop(self):
        self._running = False
        if self._task:
            self._task.cancel()
            try:
                await self._task
            except asyncio.CancelledError:
                pass
        logger.info("reconciliation_stopped")

    async def _run_loop(self):
        while self._running:
            try:
                await self.run_reconciliation_cycle()
            except asyncio.CancelledError:
                break
            except Exception as e:
                logger.error("reconciliation_cycle_failed", error=str(e))
            
            await asyncio.sleep(self.interval_seconds)

    async def run_reconciliation_cycle(self):
        """Run a single reconciliation cycle."""
        logger.debug("reconciliation_cycle_start")
        
        # 1. Fetch OMS positions
        try:
            oms_positions = await self.oms_client.get_positions()
        except Exception as e:
            logger.error("reconciliation_oms_fetch_failed", error=str(e))
            return

        # 2. Fetch internal positions
        # Context.get_all_positions() returns Dict[str, Position]
        internal_positions_obj = self.context.get_all_positions()
        internal_positions: Dict[str, float] = {}
        if internal_positions_obj:
            for symbol, pos in internal_positions_obj.items():
                internal_positions[symbol] = pos.quantity
                
        # 3. Diff positions
        all_symbols = set(oms_positions.keys()).union(set(internal_positions.keys()))
        breaks_detected = False
        
        for symbol in all_symbols:
            oms_qty = oms_positions.get(symbol, 0.0)
            internal_qty = internal_positions.get(symbol, 0.0)
            
            # Simple float comparison, might need tolerance in real life
            # but for now exact match or small epsilon
            if abs(oms_qty - internal_qty) > 1e-6:
                breaks_detected = True
                RECON_BREAKS_TOTAL.labels(strategy_id=self.strategy_id, symbol=symbol).inc()
                
                logger.error(
                    "recon_break_detected",
                    strategy_id=self.strategy_id,
                    symbol=symbol,
                    oms_qty=oms_qty,
                    internal_qty=internal_qty,
                    diff=oms_qty - internal_qty
                )
                
        # 4. Auto-quarantine if configured and breaks detected
        if breaks_detected and self.auto_quarantine:
            logger.warning("recon_auto_quarantine_triggered", strategy_id=self.strategy_id)
            self.control_plane.quarantine_strategy(
                self.strategy_id, 
                reason="reconciliation_break"
            )
            
        logger.debug("reconciliation_cycle_end", breaks_detected=breaks_detected)
