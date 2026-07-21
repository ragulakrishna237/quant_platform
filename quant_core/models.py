from enum import Enum
from pydantic import BaseModel, Field
from typing import Literal

class TickQuality(str, Enum):
    GOOD = "GOOD"
    BACKFILLED = "BACKFILLED"
    SUSPECT = "SUSPECT"

class Side(str, Enum):
    BUY = "BUY"
    SELL = "SELL"

class Tick(BaseModel):
    symbol: str
    price: float
    ts_event: int
    ts_recv: int
    seq: int
    quality: TickQuality
    schema_version: int = 1

class OrderRequest(BaseModel):
    symbol: str
    side: Side
    qty: float = Field(..., gt=0, description="Quantity must be greater than 0")
    client_order_id: str

class OrderStatus(str, Enum):
    NEW = "NEW"
    FILLED = "FILLED"
    REJECTED = "REJECTED"
    CANCELED = "CANCELED"

class OrderAck(BaseModel):
    order_id: str
    client_order_id: str
    status: OrderStatus
    symbol: str | None = None
    side: Side | None = None
    price: float | None = None
    qty: float | None = None
