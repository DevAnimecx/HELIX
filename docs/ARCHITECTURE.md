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

`core.py` owns the parser, package scaffold, subprocess execution, pytest gate, and a separate Git helper. `diagnostics.py` converts supplied observations to coverage labels and revision questions; SQLite stores diagnosis records. `verifier.py` stores executable assertion expressions and provides an optional Docker-based oracle. `evolution.py` coordinates staging, tests, evaluation, copied branches, scoring, and rudimentary meta-edit hooks. `state.py` provides fsynced atomic JSON writes, the workspace lock, integrity inspection, and conservative recovery. `schemas.py` validates adapter responses before they reach deterministic gates. `ecosystem.py` supplies independent deterministic utilities. `openai_adapter.py` supplies an experimental model-backed adapter. `meta_pipeline.py` issues five separate model calls for analyzer, retriever, allocator, proposer and evolver; the final test and acceptance gates remain deterministic.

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

## State and lineage

- `branches/<name>/`: copied package for each local branch.
- `frontier.json`: serialized branch state, histories, scores and parent links.
- `history.git`: bare Git repository of package snapshots and branch refs, enabled by default.
- `strategies.sqlite`: strategy observations and confidence records.
- Package `.helix/`: scaffold metadata, optional verifier state and lineage.
- Optional user-specified SQLite files: diagnostic memory and registry events.

`Helix.fork` copies a retained ancestor into a new branch after testing. `GitStore` creates a bare Git repository containing one commit and ref at branch creation, linked to the parent commit. Runtime state remains in copied directories and JSON; later history changes and merge parents are not guaranteed to be recorded as commits, and refs/JSON are not one transaction. Explicit hierarchical routing lives in `routing.py`; `HelixConfig(routing_path=...)` uses it to choose the starting branch in `evolve`, while the standalone `helix route` command only inspects routes. The separate `Branches` helper manages ordinary Git branches. The merge operation only handles matching non-test files and non-conflicting test unions. Engine-written JSON is replaced atomically per file, a local `.helix.lock` enforces one writer, and `helix workspace recover` handles a few clear failure modes; do not assume cross-store crash consistency, multi-machine locking, or archival retention. See [state durability and atomicity](ATOMIC_STATE.md) for the exact inventory.

## Isolation and security boundary

The local Python process has access to the workspace and to any configured credentials. Skill scripts, unit tests and verifier assertions execute as the current host user by default. `HelixConfig(worker_image=...)` optionally runs these in separate network-disabled Docker containers; Linux CI exercises the protocol with a disposable image, but this is not a hardened isolation boundary. Candidate tests can access or modify host resources. The Docker oracle first executes the skill in a network-disabled container without access to the hidden tests, then runs the hidden tests in a separate container that receives JSON input and output but not the skill. This does not protect the rest of the pipeline, and Docker is not a strong boundary against hostile code. Oracle callbacks share the process by default. No separate oracle service, secret vault, VM boundary, or prompt-injection defense is guaranteed.

The model adapter excludes `Task.oracle_test` from its task payload. This is a useful interface restriction, not an enforceable information-flow guarantee: traces, histories, skills or user-supplied inputs may themselves contain sensitive data. Review payloads and data retention with your provider. See [SECURITY.md](../SECURITY.md).

## Ecosystem utilities

The `Registry` is an SQLite-backed signature store and cursor-based event log; opt-in pre-oracle immune checks and explicitly gated insight adoption are available. It does not automatically broadcast changes to running workers. `crossover_instructions` emits instruction text and needs independent staging and tests. `resolve_environment` applies typed overrides, and `HelixConfig(environment_name=..., environment_types=...)` injects the resolved values into engine execution and oracle tasks under `_helix_context`; skills must consume them, and no environment search is automatic. `introspect` summarizes past labels. `validate_contract` supports a small JSON-like type subset; `run_pair` executes a producer and consumer around it, but is not a full JSON Schema implementation or a paired co-evolution engine. See [ecosystem workflows](ECOSYSTEM.md).

## Future direction

A complete implementation needs isolated execution and oracle services, agent role boundaries, robust provider integrations and budgets, stable task schemas, Git-backed lineage, protected baseline and test invariants, true independent final evaluation, reliable concurrency, complete meta-skill evaluation, semantic routing beyond the deterministic hierarchy, and production observability. See [Implementation status](IMPLEMENTATION_STATUS.md).
