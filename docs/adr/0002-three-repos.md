# ADR 0002: Three Repos

## Status
Accepted

## Context
We are building a quant platform that serves two primary personas: Core Platform Engineers and Quant Researchers. Code velocity, review requirements, and testing profiles differ significantly between platform code and strategy code.

## Decision
We will split the system into three logical repositories (or isolated modules):
1. `quant_core`: The execution engine, risk limits, ingestion, and networking. Highly tested, slow moving, strict code reviews.
2. `quant_api`: The user-facing API (Models, BaseStrategy). Defines the boundary.
3. `user_strategies`: The actual trading algorithms developed by quants. Fast moving, requires replay/chaos testing, looser code review on the core side.

## Consequences
- **Positive:** Clear boundaries. Quants do not need to understand Redis Pub/Sub to write a strategy. Platform engineers can refactor the engine without breaking strategies as long as `quant_api` is stable.
- **Negative:** API versioning becomes critical. We must ensure strategies are compatible with the engine version.
