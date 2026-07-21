# ADR 0003: Conflation

## Status
Accepted

## Context
Market data can arrive in massive bursts (micro-bursts). If a strategy is slow to process a tick (e.g., computing a complex model), the queue of pending ticks will grow, causing stale prices and high memory usage. 

## Decision
We will implement **Tick Conflation** in the `DataRouter` and Publisher layer.
Instead of queueing every single tick, if a new tick for symbol `X` arrives while the previous tick for `X` is still waiting to be processed, we will overwrite the old tick with the new one (Keep Latest).

## Consequences
- **Positive:** The engine never falls behind more than 1 tick per symbol. Bounded memory usage.
- **Negative:** Strategies will miss intermediate price movements (high/low within the burst). Strategies must rely on OHLCV bars if they need comprehensive price action, or we must provide burst-summarized ticks.
