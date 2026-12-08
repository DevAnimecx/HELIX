# Changelog

All notable changes to HELIX are documented here. The format follows
[Keep a Changelog](https://keepachangelog.com/en/1.1.0/), and the project uses
[Semantic Versioning](https://semver.org/spec/v2.0.0.html) for releases.

## [Unreleased]

This post-release operability update hardens workspace, adapter, and state
handling. It does not bump the public version or create a release; `0.1.1`
remains the latest release.

### Added

- Configurable workspace-lock waiting through `WorkspaceLock.acquire(timeout=...,
  poll_interval=...)` and `HelixConfig.lock_timeout` /
  `HelixConfig.lock_poll_interval`. The default remains fail-fast.
- Numeric `Retry-After` handling in the OpenAI-compatible adapter, capped by the
  new `max_retry_delay` setting; malformed or unsupported header values fall back
  to exponential backoff.
- A configurable `max_response_bytes` limit (1 MiB by default) for adapter
  responses, plus explicit validation of the provider envelope before the model
  content is parsed.
- Workspace inspection now reports duplicate branch names and paths, plus branch
  directories under `branches/` that `frontier.json` does not reference. Orphan
  directories are warnings and are never deleted by recovery.
- `helix workspace status --fail-on-errors` exits `1` when the integrity report
  contains an error-severity issue, enabling scripted checks.
- Fail-closed frontier loading: duplicate names, escaping branch paths, invalid
  generations, non-finite scores, malformed history, and unexpected fields are
  rejected before the engine trusts persisted branch state.

## [0.1.1] - 2026-12-06

This is a large feature and hardening update over `0.1.0`. It integrates the
existing routing, environment, workflow, adapter, and state features into the
engine, and adds the verification infrastructure needed to exercise them. It
does not add a sandbox, a scheduler, a hosted service, or production-readiness
claims.

### Added

- Atomic state helpers that write through a same-directory temporary file,
  flush and `fsync`, then `os.replace`; used for the frontier index, verifier
  assertions, package metadata, lineage, crossover, merge, and insight records.
- Workspace single-writer lock (`.helix.lock`) with owner metadata and
  stale-process detection, held by `Helix` for its lifetime.
- `helix workspace status`, `recover`, and `unlock` commands plus
  `inspect_workspace()` and `recover_workspace()` APIs. Recovery removes
  leftover temporary files and marks missing or invalid branches; it never
  guesses at invalid frontier JSON.
- Deterministic hierarchy routing integrated into `Helix.evolve`: when a
  routing file is configured, the task instruction selects the starting branch.
  Ambiguous or missing routes raise instead of choosing arbitrarily.
- Typed environment context injected into both execution and the oracle under
  the reserved `_helix_context` input, with base values, named overrides, and
  runtime type validation.
- Explicit adapter response schemas for labels, candidates, meta candidates,
  assertions, allocations, and intermediate pipeline roles. Candidate counts
  are checked against the requested budget, and file targets are constrained to
  relative package paths.
- Bounded retries with exponential backoff for transient provider and transport
  failures; authentication, malformed-response, and other client errors are not
  retried. Request and reported-token budgets are checked before every attempt.
- Paired benchmark harness (`benchmarks/paired.py`) with deterministic bootstrap
  confidence intervals, win/loss/tie counts, paired effect size, and optional
  cost and latency reporting. It is descriptive only, not a significance test.
- Tests for atomic writes, locking, inspection/recovery, routing selection,
  environment injection, adapter schemas and retries, paired statistics, and
  the new CLI commands.
- Preferred-package typing marker and a passing mypy configuration.
- Context-manager support for diagnosis memory and strategy stores.
- Tests for the live command, installed console scripts, and malformed task
  payloads.
- Property-based tests for conditions, contracts, parsing, routing tokens,
  budgeting, and Pareto selection.
- Opt-in Docker integration tests for the worker, assertions, and two-container
  oracle, with a minimal local test image.
- Deterministic microbenchmark harness for core primitives, explicitly scoped as
  non-evolution evidence.
- Architecture decision records, a state-durability reference, support policy,
  and governance documentation.
- Relative documentation-link checker, dependency auditing, and SBOM generation
  in CI.

### Changed

- Renumbered the release from the planned `0.2.0` to `0.1.1` while keeping
  `v0.1.0` as the published baseline. The version jump is intentionally small;
  the change set is not.
- Raised the measured coverage floor to 85% and added mypy, Docker E2E,
  documentation, and security jobs to CI.
- Pinned GitHub Actions to commit SHAs and Ruff to an exact version.
- The OpenAI adapter's user agent now derives from the package version instead
  of a hard-coded string.
- `Helix.close()` now closes the strategy store and releases the workspace lock;
  failed constructors release the lock before propagating.
- Clarified Docker evidence in the README and security policy: Linux CI now
  exercises the protocol, which remains defense-in-depth rather than a sandbox.
- Updated version metadata, citation, banner, and release documentation for
  `0.1.1`.

### Fixed

- Closed SQLite connections through context managers, removing
  `ResourceWarning`s in the test suite.
- Prevented an invalid frontier file from opening a strategy store before the
  validation error is raised.
- Resolved mypy errors in the CLI, OpenAI adapter, and contract validator.
- Validated live task fields and JSON failures before starting evolution.
- Rejected malformed model JSON and out-of-budget candidate lists before they
  reach deterministic validation.
- Write atomic files as owner-only `0600` and run the Docker worker and oracle
  as the invoking POSIX user, so packages stay readable without world-readable
  permissions.

## [0.1.0] - 2026-12-06

### Added

- Skill package scaffold and strict EARS-style instruction parser.
- JSON-in/JSON-out subprocess executor with structured traces and pytest gate.
- Coverage labels, deterministic revision questions, and SQLite diagnosis memory.
- Persistent executable assertions and escalation.
- Optional two-container Docker oracle with hidden-test separation.
- Bounded candidate evolution with staging, test gate, validation selection,
  copied branches, frontier scoring, pruning, merge, fork, and Git snapshots.
- Ecosystem primitives: registry, events, crossover, typed environments,
  contracts, introspection, immune checks, dreaming, paired execution, insight
  sharing, adversarial input suggestions, and opt-in output preferences.
- OpenAI-compatible adapter and an experimental five-role pipeline.
- Deterministic integration demo and example skill package.
- Cross-platform test suite, CI, and initial documentation.
- Project analysis, CLI reference, and cross-platform reliability documentation.
- Community health files, issue/PR templates, CodeQL scanning, and Dependabot.

### Changed

- Polished packaging metadata, README, security policy, and CI matrix.

[Unreleased]: https://github.com/DevAnimecx/HELIX/compare/v0.1.1...HEAD
[0.1.1]: https://github.com/DevAnimecx/HELIX/releases/tag/v0.1.1
[0.1.0]: https://github.com/DevAnimecx/HELIX/releases/tag/v0.1.0
