from enum import Enum
from typing import Optional, Dict

class StrategyState(str, Enum):
    RUNNING = "RUNNING"
    STOPPED = "STOPPED"
    QUARANTINED = "QUARANTINED"

class ControlPlaneAPI:
    """
    Control plane API for managing strategy lifecycle and platform safety.
    """
    def __init__(self):
        self._global_kill_switch_active: bool = False
        self._strategy_states: Dict[str, StrategyState] = {}
        
    def start_strategy(self, strategy_id: str) -> None:
        if self._global_kill_switch_active:
            raise RuntimeError("Cannot start strategy while global kill switch is active")
        self._strategy_states[strategy_id] = StrategyState.RUNNING
        
    def stop_strategy(self, strategy_id: str) -> None:
        self._strategy_states[strategy_id] = StrategyState.STOPPED
        
    def quarantine_strategy(self, strategy_id: str, reason: str) -> None:
        """Quarantine a strategy (e.g. due to bad behavior)."""
        self._strategy_states[strategy_id] = StrategyState.QUARANTINED
        # TODO: log quarantine reason

    def get_strategy_state(self, strategy_id: str) -> Optional[StrategyState]:
        return self._strategy_states.get(strategy_id)
        
    def activate_global_kill_switch(self, reason: str) -> None:
        """Immediately stop all trading activity."""
        self._global_kill_switch_active = True
        for strategy_id in self._strategy_states:
            if self._strategy_states[strategy_id] == StrategyState.RUNNING:
                self._strategy_states[strategy_id] = StrategyState.STOPPED
        # TODO: log kill switch activation
        
    def deactivate_global_kill_switch(self) -> None:
        self._global_kill_switch_active = False

    @property
    def is_kill_switch_active(self) -> bool:
        return self._global_kill_switch_active
