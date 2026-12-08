# Implementation status and roadmap

**Legend:** Implemented = available with stated limits; Partial = a primitive or prototype exists, but the requested end-to-end behavior does not; Missing = not implemented. These labels describe the current repository, not benchmark performance.

## Core roadmap

| Feature | Status | Current boundary |
|---|---|---|
| Skill directory and scaffold | Implemented | Scaffold is an echo example; no task-specific auto-bootstrap |
| EARS-style instructions | Partial | Syntax, count and ID checks; optional declarative conditions; no proof natural-language condition matches the schema |
| Deterministic scripts | Partial | Script interface exists; determinism is not enforced |
| Per-skill test gate | Partial | Host by default; the optional network-disabled Docker worker is exercised by Linux CI E2E and is not a hardened sandbox |
| Git branch helpers | Partial | Evolution snapshots branch creation as Git commits and refs; runtime copies and history JSON are not transactionally synchronized. See [state durability](ATOMIC_STATE.md) |
| Coverage judge | Partial | Deterministic observations adapter; experimental model adapter; no independent process isolation |
| Surrogate verifier | Partial | Persisted caller/model-supplied assertions; executes on host |
| Verifier escalation | Partial | Adds assertions after a trigger; no proof of increased difficulty |
| Oracle gate | Partial | Two-container Docker protocol separates skill files from hidden tests; Linux CI exercises it, but there is no independent oracle authority |
| Persistent RCA | Partial | Questions and SQLite records; no automatic next-run patch rollback |
| Five-agent pipeline | Partial | Five separately prompted model roles run in sequence; no isolated agents, verified topology-aware retrieval, or live-provider test |
| Bounded mutation | Partial | File scope, evidence strings, ID/test gates; no protected production baseline or semantic contrastive extraction |
| Frontier selection | Partial | Non-dominated sorting with weighted tie-breaking on local copied branches; no statistically robust diversity policy |
| Automatic pruning | Partial | Frontier-size and no-improvement-window pruning; current branch protected, no confidence-aware plateau model |
| Automatic merging | Partial | Explicit conservative merge only; no scheduling or general conflict resolution |
| Slow loop | Partial | Periodic meta-candidate hook; no future-productivity rollback or three-check trigger |
| Meta-productivity | Partial | Recent immediate validation gain; not a validated descendant productivity estimator |
| Cross-task strategy library | Partial | SQLite recurring-pattern records; no real strategy distillation/inheritance |
| Topology-aware loading | Partial | Deterministic explicit hierarchy routes the starting branch in `Helix.evolve` and the CLI; no semantic or model-based routing |
| Informational isolation | Partial | Coverage interface excludes verdict; two-container oracle separates skill and test mounts, but the shared host is not an independent oracle authority |
| Dynamic allocator | Partial | Heuristic upper bound and model allocator constrain K; provider responses are not guaranteed optimal |
| Retry/discard | Partial | Candidate count bounded; adapter retries transient provider/transport failures with backoff, honors numeric `Retry-After`, and caps response bytes, not semantic failures |
| Lineage | Partial | Branch creation has Git commits and refs plus JSON parent/generation; updates, merges, and runtime history are not fully audited |
| Observability / cost | Partial | JSON history and model request/token-event counters; no dashboard, hard spending cap, or complete token accounting |
| State durability | Partial | JSON state uses fsynced atomic replacement; frontier loads fail closed on invalid or escaping entries; a workspace lock enforces one writer and `workspace recover` removes temp files and marks missing branches. SQLite, package files, and Git refs are still not one transaction ([details](ATOMIC_STATE.md)) |

## Extended features

| Feature | Status | Current boundary |
|---|---|---|
| Crossover | Partial | Explicit instruction crossover, test union and comparison to both parents; no script crossover or automatic search |
| Immune system | Partial | Optional pre-oracle signature matching and worker assertion checks; informational only, no semantic discovery or hardened sandbox |
| Dreaming | Partial | Caller-driven task replay with staged children and explicit wake; no scheduler, parallel replay, or isolated job transaction |
| Symbiosis | Partial | Producer/consumer execution with contract validation; no automatic paired evolution |
| Introspection | Partial | Historical label statistics only, not runtime self-correction |
| Epigenetics | Partial | Typed context injected into engine execution and the oracle; skills must consume it; no automatic environment search |
| Adversarial stress | Partial | Bounded deterministic input mutations; no coverage-targeted generator, automatic evaluation, or scheduler |
| Telepathy | Partial | Explicit publication and recipient-side base-hash/test/validation gates; no automatic live subscription |
| Time travel | Partial | API forks a retained branch with lineage and test gate; exploration/search is caller-driven |
| User adaptation | Partial | Opt-in explicit feedback produces a density suggestion; no automatic output adaptation or behavioral profiling |

## v0.1.1 verification additions

- Added fsynced atomic writes for JSON state, a workspace single-writer lock,
  read-only integrity inspection, and opt-in recovery that removes temporary
  files and marks missing or invalid branches.
- Wired deterministic routing and typed environment context into the engine's
  execution, evaluation, and oracle paths.
- Added explicit adapter response schemas, candidate-budget enforcement, and
  bounded retries for transient provider and transport failures.
- Added `py.typed`, a passing mypy configuration, and an 85% coverage floor.
- Added property-based checks for conditions, parsing, contracts, routing
  tokens, budgets, and Pareto selection.
- Added opt-in Docker E2E tests for the worker, assertions, and two-container
  oracle; Linux CI builds a disposable image and runs them.
- Added live-command, console-entrypoint, malformed-task, state/recovery,
  routing/environment, adapter-schema, and documentation-link tests.
- Added a paired benchmark harness with bootstrap confidence intervals and
  optional cost/latency reporting. It is descriptive, not a significance test.
- Added dependency auditing, SBOM generation, commit-SHA action pinning, and an
  exact Ruff pin.
- Added a deterministic primitive benchmark harness. It does not compare
  evolution strategies or establish research results.

## Post-0.1.1 operability additions

These changes are unreleased and do not bump the public version; `0.1.1` remains
the latest release.

- Optional workspace-lock waiting with `lock_timeout` and
  `lock_poll_interval`; the default is still fail-fast.
- Numeric `Retry-After` handling, a configurable retry-delay cap, and a
  `max_response_bytes` limit in the OpenAI-compatible adapter.
- Workspace inspection for duplicate branch entries and orphaned branch
  directories, with an optional `--fail-on-errors` exit code.
- Fail-closed frontier loading that rejects duplicate names, escaping paths,
  invalid generations, non-finite scores, and malformed history.

Still missing: a live-provider contract test, concurrency and cancellation tests,
mutation testing, full cross-store crash consistency, and independent
isolation/oracle services.

## Suggested milestones

1. **Safety foundation:** move all generated code and tests into isolated disposable workers; separate oracle service and private data; add resource and network controls.
2. **Correctness and contracts:** machine-checkable activation schema, protected baseline, mutation invariants, deterministic result schemas, durable state and crash recovery.
3. **Real agents:** production provider adapters, structured outputs, budgets, bounded retries, traceable five-agent roles, and automated RCA outcome checks.
4. **Evaluation:** held-out final test set distinct from repeated tuning, reproducible benchmarks, paired comparisons, failure analysis and cost reporting.
5. **Evolution:** Git-backed lineage, proper Pareto/frontier lifecycle, future-productivity meta evaluation, safe rollback, concurrency and scheduling.
6. **Ecosystem:** connect signature retrieval, crossover, contracts, events, adversarial tasks and offline consolidation through the same isolated gates.
7. **Production operations:** access control, audit logs, metrics, secrets management, incident response, releases and independent security review.

The targets and novelty claims in the original vision remain hypotheses until measured and independently validated.
