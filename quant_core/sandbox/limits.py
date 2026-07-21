import structlog

logger = structlog.get_logger(__name__)

try:
    import resource
    HAS_RESOURCE = True
except ImportError:
    HAS_RESOURCE = False

def set_resource_limits(max_memory_mb: int, max_cpu_time_sec: int) -> None:
    """
    Set resource limits for the current process.
    Uses the `resource` module on Unix/Linux. On Windows, logs a warning and does nothing.
    """
    if not HAS_RESOURCE:
        logger.warning(
            "Resource limits are not supported on this platform (Windows). "
            "Ignoring limits.",
            max_memory_mb=max_memory_mb,
            max_cpu_time_sec=max_cpu_time_sec
        )
        return

    try:
        # Set CPU time limit
        if max_cpu_time_sec > 0:
            resource.setrlimit(resource.RLIMIT_CPU, (max_cpu_time_sec, max_cpu_time_sec))
            logger.info("Set CPU time limit", max_cpu_time_sec=max_cpu_time_sec)
        
        # Set memory limit
        if max_memory_mb > 0:
            max_memory_bytes = max_memory_mb * 1024 * 1024
            resource.setrlimit(resource.RLIMIT_AS, (max_memory_bytes, max_memory_bytes))
            logger.info("Set memory limit", max_memory_mb=max_memory_mb)
            
    except ValueError as e:
        logger.error("Failed to set resource limits", error=str(e))
    except Exception as e:
        logger.exception("Unexpected error setting resource limits", error=str(e))
