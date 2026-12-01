# Implementation status and roadmap

**Legend:** Implemented = available with stated limits; Partial = a primitive or prototype exists, but the requested end-to-end behavior does not; Missing = not implemented. These labels describe the current repository, not benchmark performance.

## Core roadmap

| Feature | Status | Current boundary |
|---|---|---|
| Skill directory and scaffold | Implemented | Scaffold is an echo example; no task-specific auto-bootstrap |
| EARS-style instructions | Partial | Syntax, count and ID checks; optional declarative conditions; no proof natural-language condition matches the schema |
| Deterministic scripts | Partial | Script interface exists; determinism is not enforced |
| Per-skill test gate | Partial | Host by default; optional network-disabled Docker worker not verified here and not a hardened sandbox |
| Git branch helpers | Partial | Evolution snapshots branch creation as Git commits and refs; runtime copies and history JSON are not transactionally synchronized |
| Coverage judge | Partial | Deterministic observations adapter; experimental model adapter; no independent process isolation |
| Surrogate verifier | Partial | Persisted caller/model-supplied assertions; executes on host |
| Verifier escalation | Partial | Adds assertions after a trigger; no proof of increased difficulty |
| Oracle gate | Partial | Two-container Docker protocol separates skill files from hidden tests; no separate authority or live Docker verification here |
| Persistent RCA | Partial | Questions and SQLite records; no automatic next-run patch rollback |
| Five-agent pipeline | Partial | Five separately prompted model roles run in sequence; no isolated agents, verified topology-aware retrieval, or live-provider test |
| Bounded mutation | Partial | File scope, evidence strings, ID/test gates; no protected production baseline or semantic contrastive extraction |
| Frontier selection | Partial | Non-dominated sorting with weighted tie-breaking on local copied branches; no statistically robust diversity policy |
| Automatic pruning | Partial | Frontier-size and no-improvement-window pruning; current branch protected, no confidence-aware plateau model |
| Automatic merging | Partial | Explicit conservative merge only; no scheduling or general conflict resolution |
| Slow loop | Partial | Periodic meta-candidate hook; no future-productivity rollback or three-check trigger |
| Meta-productivity | Partial | Recent immediate validation gain; not a validated descendant productivity estimator |
| Cross-task strategy library | Partial | SQLite recurring-pattern records; no real strategy distillation/inheritance |
| Topology-aware loading | Partial | Deterministic explicit hierarchy and CLI routing; not integrated into executor or semantic model-based routing |
| Informational isolation | Partial | Coverage interface excludes verdict; two-container oracle separates skill and test mounts, but the shared host is not an independent oracle authority |
| Dynamic allocator | Partial | Heuristic upper bound and model allocator constrain K; provider responses are not guaranteed optimal |
| Retry/discard | Partial | Candidate count bounded; no full retry strategy |
| Lineage | Partial | Branch creation has Git commits and refs plus JSON parent/generation; updates, merges, and runtime history are not fully audited |
| Observability / cost | Partial | JSON history and model request/token-event counters; no dashboard, hard spending cap, or complete token accounting |

