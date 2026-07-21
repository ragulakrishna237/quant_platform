# Service Level Objectives (SLOs)

## 1. Tick to Trade Latency
**SLI**: Time measured from `ts_recv` (MDS ingestion) to the OMS request creation time.
**SLO**: 99th percentile < 1ms over a 5-minute window.
**Objective**: Ensure the engine responds to market data updates within low latency bounds.

## 2. Ingestion Quality
**SLI**: Percentage of ticks marked as `GOOD` vs total ticks received.
**SLO**: > 99.9% over a 1-hour window.
**Objective**: Detect issues with market data feeds or our normalization layer.

## 3. Order Fill Rate
**SLI**: Ratio of `FILLED` orders vs `NEW` orders submitted.
**SLO**: > 95% filled over a 1-day window.
**Objective**: Track execution quality and market impact.

## 4. Engine Uptime
**SLI**: Time the `/health` endpoint returns 200 OK.
**SLO**: 99.99% availability per month.
**Objective**: High availability for the core trading engine.
