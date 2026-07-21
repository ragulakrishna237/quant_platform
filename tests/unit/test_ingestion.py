import pytest
import asyncio
import time
import json
from unittest.mock import AsyncMock, MagicMock

from quant_core.models import Tick, TickQuality
from quant_core.ingestion.client import MarketDataClient
from quant_core.ingestion.normalizer import Normalizer
from quant_core.ingestion.quality import QualityGate
from quant_core.ingestion.backfill import BackfillManager
from quant_core.ingestion.publisher import RedisPublisher
from quant_core.services.data_router import DataRouter

@pytest.mark.asyncio
async def test_client_heartbeat():
    messages = []
    async def on_message(msg):
        messages.append(msg)
        
    client = MarketDataClient("ws://test", on_message, heartbeat_timeout_s=0.2, max_backoff_s=0.1)
    
    # Start client
    await client.connect()
    
    # Feed a heartbeat
    await client.handle_raw_message('{"type": "heartbeat"}')
    assert len(messages) == 0
    assert client._connected == True
    
    # Wait for heartbeat timeout
    await asyncio.sleep(0.3)
    
    # Should have declared feed dead and disconnected
    assert client._connected == False
    
    await client.disconnect()

def test_normalizer():
    normalizer = Normalizer()
    
    # Valid payload
    payload = {"sym": "BTC-USD", "p": 50000.0, "ts": 1600000000000000000, "seq": 100, "unknown": "field"}
    tick = normalizer.normalize(payload)
    
    assert tick is not None
    assert tick.symbol == "BTC-USD"
    assert tick.price == 50000.0
    assert tick.ts_event == 1600000000000000000
    assert tick.seq == 100
    assert tick.quality == TickQuality.GOOD
    assert tick.ts_recv > 0
    
    # Malformed payload
    assert normalizer.normalize({"sym": "BTC-USD"}) is None
    assert normalizer.normalize({"sym": "BTC-USD", "p": "invalid", "ts": 123, "seq": 1}) is None
    assert normalizer.normalize_raw("not json") is None
    assert normalizer.normalize_raw("{invalid json") is None

def test_quality_gate():
    gate = QualityGate(max_price_change_pct=0.10, max_stale_s=5.0)
    
    now_ns = time.time_ns()
    
    # Good tick
    tick1 = Tick(symbol="BTC", price=100.0, ts_event=now_ns, ts_recv=now_ns, seq=1, quality=TickQuality.GOOD)
    assert gate.check_tick(tick1) == tick1
    
    # Price <= 0
    tick2 = Tick(symbol="BTC", price=-1.0, ts_event=now_ns, ts_recv=now_ns, seq=2, quality=TickQuality.GOOD)
    assert gate.check_tick(tick2) is None
    assert tick2.quality == TickQuality.SUSPECT
    
    # Price jump > 10%
    tick3 = Tick(symbol="BTC", price=111.0, ts_event=now_ns, ts_recv=now_ns, seq=3, quality=TickQuality.GOOD)
    assert gate.check_tick(tick3) is None
    assert tick3.quality == TickQuality.SUSPECT
    
    # Stale tick
    stale_ns = now_ns - int(6e9)
    tick4 = Tick(symbol="ETH", price=200.0, ts_event=stale_ns, ts_recv=now_ns, seq=1, quality=TickQuality.GOOD)
    assert gate.check_tick(tick4) is None
    assert tick4.quality == TickQuality.SUSPECT

@pytest.mark.asyncio
async def test_backfill_manager():
    replay_mock = AsyncMock()
    snapshot_mock = AsyncMock()
    normalizer = Normalizer()
    
    manager = BackfillManager(replay_mock, snapshot_mock, normalizer.normalize)
    
    now_ns = time.time_ns()
    
    # First tick
    tick1 = Tick(symbol="BTC", price=100.0, ts_event=now_ns, ts_recv=now_ns, seq=10, quality=TickQuality.GOOD)
    res = await manager.process_tick(tick1)
    assert len(res) == 1
    assert res[0] == tick1
    
    # In order tick
    tick2 = Tick(symbol="BTC", price=101.0, ts_event=now_ns, ts_recv=now_ns, seq=11, quality=TickQuality.GOOD)
    res = await manager.process_tick(tick2)
    assert len(res) == 1
    assert res[0] == tick2
    
    # Gap detected (seq 13, missing 12)
    tick3 = Tick(symbol="BTC", price=102.0, ts_event=now_ns, ts_recv=now_ns, seq=13, quality=TickQuality.GOOD)
    
    # Mock replay to return missing tick
    replay_mock.return_value = [{"sym": "BTC", "p": 101.5, "ts": now_ns, "seq": 12}]
    
    res = await manager.process_tick(tick3)
    assert len(res) == 2
    assert res[0].seq == 12
    assert res[0].quality == TickQuality.BACKFILLED
    assert res[1] == tick3
    
    # Gap detected, replay too old, snapshot resync
    tick4 = Tick(symbol="ETH", price=200.0, ts_event=now_ns, ts_recv=now_ns, seq=100, quality=TickQuality.GOOD)
    await manager.process_tick(tick4) # init ETH
    
    tick5 = Tick(symbol="ETH", price=201.0, ts_event=now_ns, ts_recv=now_ns, seq=105, quality=TickQuality.GOOD)
    replay_mock.return_value = None # Too old
    snapshot_mock.return_value = {"sym": "ETH", "p": 200.5, "ts": now_ns, "seq": 104}
    
    res = await manager.process_tick(tick5)
    assert len(res) == 1
    assert res[0].seq == 104
    assert res[0].quality == TickQuality.BACKFILLED
    assert manager._last_seq["ETH"] == 104

@pytest.mark.asyncio
async def test_publisher_and_router():
    redis_mock = AsyncMock()
    publisher = RedisPublisher(redis_mock)
    
    now_ns = time.time_ns()
    tick = Tick(symbol="BTC", price=100.0, ts_event=now_ns, ts_recv=now_ns, seq=1, quality=TickQuality.GOOD)
    
    await publisher.publish(tick)
    redis_mock.set.assert_called_once()
    redis_mock.publish.assert_called_once()
    
    # Test router conflation (keeps latest)
    router = DataRouter(publisher, maxsize=1)
    await router.start()
    
    # Fill queue and trigger conflation
    router.route_tick(Tick(symbol="ETH", price=200.0, ts_event=now_ns, ts_recv=now_ns, seq=1, quality=TickQuality.GOOD))
    router.route_tick(Tick(symbol="ETH", price=201.0, ts_event=now_ns, ts_recv=now_ns, seq=2, quality=TickQuality.GOOD))
    
    # Small sleep to let the first tick be processed, then flood the queue again
    await asyncio.sleep(0.01)
    
    router.route_tick(Tick(symbol="ETH", price=202.0, ts_event=now_ns, ts_recv=now_ns, seq=3, quality=TickQuality.GOOD))
    router.route_tick(Tick(symbol="ETH", price=203.0, ts_event=now_ns, ts_recv=now_ns, seq=4, quality=TickQuality.GOOD))
    router.route_tick(Tick(symbol="ETH", price=204.0, ts_event=now_ns, ts_recv=now_ns, seq=5, quality=TickQuality.GOOD))
    
    # Wait for router to process
    await asyncio.sleep(0.2)
    await router.stop()
    
    # Verify the exact ticks published. 
    # At minimum, seq=5 MUST be published because it was the latest in the conflated batch.
    published_seqs = []
    for call in redis_mock.publish.call_args_list:
        msg = json.loads(call[0][1])
        published_seqs.append(msg["seq"])
    
    assert 5 in published_seqs, f"Expected seq=5 (latest) to be published, got {published_seqs}"
