import time
import json
from typing import Optional

import structlog
from prometheus_client import Counter

from quant_core.models import Tick, TickQuality

logger = structlog.get_logger(__name__)

NORMALIZER_PROCESSED = Counter("normalizer_processed_total", "Total ticks processed by normalizer", ["status"])

class Normalizer:
    """
    Normalizes vendor JSON into canonical Tick models.
    Stamps ts_recv, ignores unknown fields, quarantines malformed payloads.
    """
    def __init__(self):
        pass
        
    def normalize(self, vendor_payload: dict, ts_recv: Optional[int] = None) -> Optional[Tick]:
        """
        Convert vendor dictionary to canonical Tick.
        If ts_recv is not provided, uses current time in nanoseconds.
        Returns None if payload is malformed (quarantined).
        """
        if ts_recv is None:
            ts_recv = time.time_ns()
            
        try:
            # Expected vendor fields: sym, p, ts, seq
            # Map them to canonical Tick fields
            
            # If the payload is already somewhat close to Tick, we can map it.
            # Let's assume a generic vendor format:
            # {"sym": "BTC-USD", "p": 50000.0, "ts": 1600000000000000000, "seq": 100}
            # Or it might be using canonical names already.
            
            symbol = vendor_payload.get("sym") or vendor_payload.get("symbol")
            price = vendor_payload.get("p") or vendor_payload.get("price")
            ts_event = vendor_payload.get("ts") or vendor_payload.get("ts_event")
            seq = vendor_payload.get("seq")
            
            if symbol is None or price is None or ts_event is None or seq is None:
                raise ValueError("Missing required fields (symbol, price, ts_event, seq)")
                
            tick = Tick(
                symbol=str(symbol),
                price=float(price),
                ts_event=int(ts_event),
                ts_recv=ts_recv,
                seq=int(seq),
                quality=TickQuality.GOOD
            )
            NORMALIZER_PROCESSED.labels(status="success").inc()
            return tick
            
        except Exception as e:
            logger.warning("payload_quarantined", payload=vendor_payload, error=str(e))
            NORMALIZER_PROCESSED.labels(status="quarantined").inc()
            return None

    def normalize_raw(self, raw_json: str, ts_recv: Optional[int] = None) -> Optional[Tick]:
        """Parse raw JSON string and normalize."""
        try:
            payload = json.loads(raw_json)
            return self.normalize(payload, ts_recv)
        except json.JSONDecodeError as e:
            logger.warning("payload_quarantined_json_error", payload=raw_json, error=str(e))
            NORMALIZER_PROCESSED.labels(status="quarantined").inc()
            return None
