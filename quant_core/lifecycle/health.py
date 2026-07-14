import threading
import uvicorn
from fastapi import FastAPI, Response, status
from quant_core.observability.logger import get_logger

logger = get_logger(__name__)

app = FastAPI(title="Quant Platform Health", version="1.0.0")

class HealthState:
    is_live = True
    is_ready = False

@app.get("/health/liveness")
def liveness():
    """Liveness probe - is the process running?"""
    if HealthState.is_live:
        return {"status": "ok"}
    return Response(status_code=status.HTTP_503_SERVICE_UNAVAILABLE, content={"status": "dead"})

@app.get("/health/readiness")
def readiness():
    """Readiness probe - is the system ready to process data?"""
    if HealthState.is_ready:
        return {"status": "ok"}
    return Response(status_code=status.HTTP_503_SERVICE_UNAVAILABLE, content={"status": "not_ready"})

def set_ready(ready: bool):
    """Update readiness state."""
    HealthState.is_ready = ready
    logger.info("Readiness state updated", is_ready=ready)

def start_health_server(host: str = "0.0.0.0", port: int = 8080):
    """Starts the health server in a background thread."""
    def run():
        logger.info("Starting health server", host=host, port=port)
        config = uvicorn.Config(app, host=host, port=port, log_level="error")
        server = uvicorn.Server(config)
        # Disable signal handlers to prevent ValueError when running in a thread
        import asyncio
        loop = asyncio.new_event_loop()
        asyncio.set_event_loop(loop)
        
        # Override the install_signal_handlers method to do nothing
        server.install_signal_handlers = lambda: None
        
        loop.run_until_complete(server.serve())
        
    thread = threading.Thread(target=run, daemon=True)
    thread.start()
    return thread
