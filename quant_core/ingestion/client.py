import asyncio
import random
import time
import json
from typing import Callable, Awaitable, Optional

import structlog
from prometheus_client import Counter, Gauge

logger = structlog.get_logger(__name__)

# Metrics
CLIENT_RECONNECTS = Counter("client_reconnects_total", "Total number of client reconnections")
CLIENT_MESSAGES_RECV = Counter("client_messages_recv_total", "Total messages received by client", ["type"])
CLIENT_DEAD_FEED = Counter("client_dead_feed_total", "Total times feed was declared dead")
CLIENT_CONNECTED = Gauge("client_connected", "1 if client is connected, 0 otherwise")

class MarketDataClient:
    """
    Client for receiving market data from the MDS.
    Includes heartbeat awareness and backoff+jitter reconnect.
    """
    def __init__(
        self, 
        endpoint: str, 
        on_message: Callable[[dict], Awaitable[None]],
        heartbeat_timeout_s: float = 5.0,
        max_backoff_s: float = 60.0
    ):
        self.endpoint = endpoint
        self.on_message = on_message
        self.heartbeat_timeout_s = heartbeat_timeout_s
        self.max_backoff_s = max_backoff_s
        
        self._connected = False
        self._last_msg_time = 0.0
        self._task: Optional[asyncio.Task] = None
        self._monitor_task: Optional[asyncio.Task] = None
        self._stop_event = asyncio.Event()

    async def connect(self):
        """Connect with backoff and jitter."""
        self._stop_event.clear()
        self._task = asyncio.create_task(self._run_loop())
        self._monitor_task = asyncio.create_task(self._monitor_heartbeat())
        logger.info("client_started", endpoint=self.endpoint)

    async def disconnect(self):
        self._stop_event.set()
        if self._task:
            self._task.cancel()
        if self._monitor_task:
            self._monitor_task.cancel()
        self._connected = False
        CLIENT_CONNECTED.set(0)
        logger.info("client_stopped", endpoint=self.endpoint)

    async def _run_loop(self):
        backoff = 1.0
        while not self._stop_event.is_set():
            try:
                await self._connect_and_receive()
                # If we exit cleanly but not stopped, reset backoff
                backoff = 1.0
            except asyncio.CancelledError:
                break
            except Exception as e:
                logger.error("client_error", error=str(e), endpoint=self.endpoint)
                CLIENT_RECONNECTS.inc()
                self._connected = False
                CLIENT_CONNECTED.set(0)
                
                # Backoff with jitter
                jitter = random.uniform(0, 0.2 * backoff)
                sleep_time = min(backoff + jitter, self.max_backoff_s)
                logger.info("client_reconnecting", sleep_time=sleep_time)
                await asyncio.sleep(sleep_time)
                backoff = min(backoff * 2, self.max_backoff_s)

    async def _connect_and_receive(self):
        # Stub for actual connection logic (e.g. websockets)
        self._connected = True
        CLIENT_CONNECTED.set(1)
        self._last_msg_time = time.time()
        logger.info("client_connected", endpoint=self.endpoint)
        
        # Simulated receive loop
        while self._connected and not self._stop_event.is_set():
            await asyncio.sleep(0.1) # Simulate waiting for data
            # In a real implementation, we would read from the socket here.
            # If the socket is closed, we raise an exception or break.
            pass

    async def _monitor_heartbeat(self):
        """Monitor for heartbeats and declare feed DEAD if no message received."""
        while not self._stop_event.is_set():
            await asyncio.sleep(1.0)
            if not self._connected:
                continue
                
            now = time.time()
            if now - self._last_msg_time > self.heartbeat_timeout_s:
                logger.warning("feed_dead", last_msg_time=self._last_msg_time, timeout=self.heartbeat_timeout_s)
                CLIENT_DEAD_FEED.inc()
                # Force reconnect by breaking the connection
                self._connected = False
                CLIENT_CONNECTED.set(0)
                # In a real implementation, we would close the socket here.

    async def handle_raw_message(self, raw_msg: str):
        """Called by the receive loop when a message arrives."""
        self._last_msg_time = time.time()
        try:
            msg = json.loads(raw_msg)
            msg_type = msg.get("type", "unknown")
            CLIENT_MESSAGES_RECV.labels(type=msg_type).inc()
            
            if msg_type == "heartbeat":
                # Heartbeat but no ticks -> quiet market, fine.
                pass
            else:
                await self.on_message(msg)
        except json.JSONDecodeError:
            logger.warning("malformed_json_received", payload=raw_msg)
            CLIENT_MESSAGES_RECV.labels(type="malformed").inc()
