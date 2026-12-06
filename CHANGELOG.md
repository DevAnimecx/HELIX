# Changelog

All notable changes to HELIX are documented here. The format follows
[Keep a Changelog](https://keepachangelog.com/en/1.1.0/), and the project uses
[Semantic Versioning](https://semver.org/spec/v2.0.0.html) for releases.

## [Unreleased]

## [0.2.0] - 2026-12-06

### Added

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

- Raised the measured coverage floor to 85% and added mypy, Docker E2E,
  documentation, and security jobs to CI.
- Pinned GitHub Actions to commit SHAs and Ruff to an exact version.
- Clarified Docker evidence in the README and security policy: Linux CI now
  exercises the protocol, which remains defense-in-depth rather than a sandbox.
- Updated version metadata, citation, banner, and release documentation for
  `0.2.0`.

### Fixed

- Closed SQLite connections through context managers, removing
  `ResourceWarning`s in the test suite.
- Prevented an invalid frontier file from opening a strategy store before the
  validation error is raised.
- Resolved mypy errors in the CLI, OpenAI adapter, and contract validator.
- Validated live task fields and JSON failures before starting evolution.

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

[Unreleased]: https://github.com/DevAnimecx/HELIX/compare/v0.2.0...HEAD
[0.2.0]: https://github.com/DevAnimecx/HELIX/releases/tag/v0.2.0
[0.1.0]: https://github.com/DevAnimecx/HELIX/releases/tag/v0.1.0
