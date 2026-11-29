# Architecture

This document describes the implemented local prototype and its trust boundaries. It is not a specification of future behavior.

## Components

```text
                    ┌──────────────────────┐
 CLI / Python API ─►│ skill package        │
                    │ SKILL / scripts/tests│
                    └──────────┬───────────┘
                               │
                ┌──────────────▼──────────────┐
                │ host subprocess executor    │────► JSON trace
                └─────────────────────────────┘
                               │
                   adapter-supplied observations
                               │
                ┌──────────────▼──────────────┐
                │ coverage labels + questions │
                └──────────────┬──────────────┘
                               │
                    candidate(s) from adapter
                               │
                ┌──────────────▼──────────────┐
                │ copy → apply → validate     │
                │ → pytest → oracle callback  │
                └──────────────┬──────────────┘
                               │
              strict validation improvement / no training regression
                               │
                ┌──────────────▼──────────────┐
                │ directory branch + history  │
                │ frontier JSON / SQLite      │
                └─────────────────────────────┘
```

`core.py` owns the parser, package scaffold, subprocess execution, pytest gate, and a separate Git helper. `diagnostics.py` converts supplied observations to coverage labels and revision questions; SQLite stores diagnosis records. `verifier.py` stores executable assertion expressions and provides an optional Docker-based oracle. `evolution.py` coordinates staging, tests, evaluation, copied branches, scoring, and rudimentary meta-edit hooks. `ecosystem.py` supplies independent deterministic utilities. `openai_adapter.py` supplies an experimental model-backed adapter. `meta_pipeline.py` issues five separate model calls for analyzer, retriever, allocator, proposer and evolver; the final test and acceptance gates remain deterministic.

## Fast-loop prototype

1. Validate the current package and execute `scripts/run.py` on a training input.
2. Ask the configured adapter for coverage observations; pass them through deterministic label validation. No verdict is passed to the observation method.
3. Obtain a training verdict through the configured oracle callback and construct revision questions.
4. Run configured verifier assertions; if they pass while the oracle fails, ask the adapter for additional assertions.
5. Measure the parent on caller-supplied validation tasks.
6. Ask for up to `K_max` candidates. Each targets one permitted file and must reference an observed label-evidence string or serialized trace.
7. For each candidate, copy the package to a temporary directory, apply the file replacement, validate instruction IDs, run skill tests, and call the oracle on validation and training tasks.
8. A candidate is eligible when validation strictly improves over the best seen candidate and a previously passing training task does not regress. Retain the winning copy as a child branch.
9. Update history, score active branches, rank non-dominated fronts, and prune by frontier size and plateau window. Periodically ask for meta candidates when recent productivity is low.

The same reused validation tasks influence selection, so they are a tuning set, not a final unbiased test set. The current loop is largely sequential; `parallel_workers` is configuration only. The experimental five-role adapter runs the five model calls sequentially in the same process; it is not an isolated or independently verified agent system. Current meta-candidate acceptance uses immediate task validation rather than measured future improver performance.

