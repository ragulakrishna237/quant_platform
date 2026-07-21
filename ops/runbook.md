# Quant Platform Runbook

## Alert: High Tick to Trade Latency
1. Check Grafana dashboards for specific strategy delays.
2. Verify CPU utilization of the platform container. If high, check if we need to scale out processes (ADR-0001).
3. Check Redis queue size; if queue is backing up, Conflation (ADR-0003) might be dropping updates, meaning the engine is starved.

## Alert: Low Tick Quality
1. Verify the MDS upstream provider status.
2. Check `quant_core/ingestion/normalizer.py` logs for malformed payloads.
3. If structural changes in MDS API, update the schema and restart the service.

## Alert: Engine Watchdog Restarts
1. A strategy might be stuck in an infinite loop or leaking memory.
2. Search Kibana/Splunk for `Watchdog timeout`.
3. Revert the latest strategy deployment.
4. Escalate to the strategy author.

## Disaster Recovery
1. Run `make demo` down or `docker-compose down`.
2. Clear redis data if corrupted (`docker-compose rm -v redis`).
3. Bring up the platform. Backfill will sync missing ticks.
