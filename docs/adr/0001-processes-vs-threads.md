# ADR 0001: Processes vs Threads

## Status
Accepted

## Context
We need to run multiple quantitative trading strategies concurrently. These strategies execute CPU-bound workloads (mathematical models, indicator calculations) and I/O-bound workloads (fetching ticks, placing orders).

In Python, the Global Interpreter Lock (GIL) prevents multiple native threads from executing Python bytecodes at once. This means CPU-bound strategies running in threads would block each other.

## Decision
We will use **isolated Processes** (or Containers) for each strategy deployment rather than running multiple strategies in threads within a single Python process.

## Consequences
- **Positive:** True parallelism on multi-core systems. One misbehaving strategy (e.g., infinite loop, segfault) will not crash the entire platform or affect sibling strategies.
- **Negative:** Higher memory overhead per strategy. Harder to share memory/state (requires Redis or IPC).
