import pytest
import asyncio
from unittest.mock import AsyncMock, MagicMock, patch

from quant_core.lifecycle.reconciliation import ReconciliationService
from quant_core.control_plane.api import ControlPlaneAPI, StrategyState
from quant_api.models import Position

@pytest.fixture
def mock_oms_client():
    client = AsyncMock()
    client.get_positions.return_value = {}
    return client

@pytest.fixture
def mock_context():
    context = MagicMock()
    context.get_all_positions.return_value = {}
    return context

@pytest.fixture
def control_plane():
    return ControlPlaneAPI()

@pytest.mark.asyncio
async def test_reconciliation_no_breaks(mock_oms_client, mock_context, control_plane):
    # Setup matching positions
    mock_oms_client.get_positions.return_value = {"AAPL": 100.0, "MSFT": -50.0}
    mock_context.get_all_positions.return_value = {
        "AAPL": Position(symbol="AAPL", quantity=100.0, average_price=150.0),
        "MSFT": Position(symbol="MSFT", quantity=-50.0, average_price=300.0),
    }
    
    service = ReconciliationService(
        oms_client=mock_oms_client,
        context=mock_context,
        control_plane=control_plane,
        strategy_id="strat_1",
        auto_quarantine=True
    )
    
    control_plane.start_strategy("strat_1")
    
    # Run one cycle
    await service.run_reconciliation_cycle()
    
    # Check that quarantine was NOT called
    assert control_plane.get_strategy_state("strat_1") == StrategyState.RUNNING

@pytest.mark.asyncio
async def test_reconciliation_with_breaks_no_quarantine(mock_oms_client, mock_context, control_plane):
    # Setup mismatching positions
    mock_oms_client.get_positions.return_value = {"AAPL": 100.0}
    mock_context.get_all_positions.return_value = {
        "AAPL": Position(symbol="AAPL", quantity=50.0, average_price=150.0),
    }
    
    service = ReconciliationService(
        oms_client=mock_oms_client,
        context=mock_context,
        control_plane=control_plane,
        strategy_id="strat_1",
        auto_quarantine=False
    )
    
    control_plane.start_strategy("strat_1")
    
    with patch("quant_core.lifecycle.reconciliation.RECON_BREAKS_TOTAL.labels") as mock_metric:
        mock_inc = MagicMock()
        mock_metric.return_value.inc = mock_inc
        
        await service.run_reconciliation_cycle()
        
        # Metric should be incremented
        mock_metric.assert_called_with(strategy_id="strat_1", symbol="AAPL")
        mock_inc.assert_called_once()
        
    # Check that quarantine was NOT called (auto_quarantine=False)
    assert control_plane.get_strategy_state("strat_1") == StrategyState.RUNNING

@pytest.mark.asyncio
async def test_reconciliation_with_breaks_auto_quarantine(mock_oms_client, mock_context, control_plane):
    # Setup mismatching positions (OMS has MSFT, internal doesn't)
    mock_oms_client.get_positions.return_value = {"AAPL": 100.0, "MSFT": 10.0}
    mock_context.get_all_positions.return_value = {
        "AAPL": Position(symbol="AAPL", quantity=100.0, average_price=150.0),
    }
    
    service = ReconciliationService(
        oms_client=mock_oms_client,
        context=mock_context,
        control_plane=control_plane,
        strategy_id="strat_1",
        auto_quarantine=True
    )
    
    control_plane.start_strategy("strat_1")
    
    with patch("quant_core.lifecycle.reconciliation.RECON_BREAKS_TOTAL.labels") as mock_metric:
        mock_inc = MagicMock()
        mock_metric.return_value.inc = mock_inc
        
        await service.run_reconciliation_cycle()
        
        # Metric should be incremented for MSFT
        mock_metric.assert_called_with(strategy_id="strat_1", symbol="MSFT")
        mock_inc.assert_called_once()
        
    # Check that quarantine WAS called
    assert control_plane.get_strategy_state("strat_1") == StrategyState.QUARANTINED

@pytest.mark.asyncio
async def test_reconciliation_oms_fetch_error(mock_oms_client, mock_context, control_plane):
    # Setup OMS error
    mock_oms_client.get_positions.side_effect = Exception("OMS down")
    
    service = ReconciliationService(
        oms_client=mock_oms_client,
        context=mock_context,
        control_plane=control_plane,
        strategy_id="strat_1",
        auto_quarantine=True
    )
    
    control_plane.start_strategy("strat_1")
    
    # Should not crash, and should not quarantine
    await service.run_reconciliation_cycle()
    
    assert control_plane.get_strategy_state("strat_1") == StrategyState.RUNNING
