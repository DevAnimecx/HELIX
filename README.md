<div align="center">

<img src="docs/assets/helix-banner.svg" alt="HELIX — observable, evidence-guided skill evolution" width="100%">

# HELIX

**An experimental framework for observable, evidence-guided skill evolution.**

[![CI](https://github.com/DevAnimecx/HELIX/actions/workflows/ci.yml/badge.svg)](https://github.com/DevAnimecx/HELIX/actions/workflows/ci.yml)
[![CodeQL](https://github.com/DevAnimecx/HELIX/actions/workflows/codeql.yml/badge.svg)](https://github.com/DevAnimecx/HELIX/actions/workflows/codeql.yml)
[![Python 3.12+](https://img.shields.io/badge/python-3.12%2B-3776ab.svg)](https://www.python.org/downloads/)
[![License: MIT](https://img.shields.io/badge/license-MIT-22c55e.svg)](LICENSE)

**Created and maintained by [Adarsh Kushwah](https://github.com/DevAnimecx).**

[Quick start](#quick-start) · [Analysis](docs/PROJECT_ANALYSIS.md) · [Skill guide](docs/SKILL_GUIDE.md) · [CLI reference](docs/CLI_REFERENCE.md) · [Architecture](docs/ARCHITECTURE.md) · [Roadmap](docs/IMPLEMENTATION_STATUS.md) · [Contributing](CONTRIBUTING.md) · [Security](SECURITY.md)

</div>

> [!WARNING]
> **HELIX is a research prototype, not a production autonomous-agent platform.**
> Generated code, skill tests, and verifier assertions run on the host by default. The optional Docker worker and oracle are defense-in-depth, not a hardened multi-tenant sandbox. Do not use untrusted skills, model output, production secrets, or sensitive data. Read [SECURITY.md](SECURITY.md) and [Implementation status](docs/IMPLEMENTATION_STATUS.md) first.

---

## Why HELIX?

Most agent skills are static instructions. When they fail, a person has to notice the failure, reconstruct the context, edit the instructions, and hope the change did not break something else.

HELIX treats a skill as a **versionable package** with explicit instructions, executable behavior, traces, tests, evidence, and candidate revisions. The goal is not to assume that a model-generated patch is correct. The goal is to make each proposed improvement **observable and testable**.

```text
Skill package ───► Execute ───► Coverage observations ───► Diagnosis
      ▲                                                      │
      │                     Candidate edit ◄─────────────────┘
      │                           │
      └──── retain candidate ◄────┴──── tests + oracle + validation
```

The repository deliberately separates:

- **evidence** (what was observed in a trace) from **verdicts** (whether the task passed);
- **proposal** (adapter-generated candidate edits) from **selection** (deterministic gates);
- **runtime branches** (copied packages) from **Git snapshots** (lineage records).

## At a glance

| Area | Available today | Important limitation |
|---|---|---|
| Skill packages | Scaffold, EARS-style parser, scripts, pytest gate, prompts, meta files | The parser checks syntax, not semantic atomicity |
| Execution | JSON-in/JSON-out subprocess with structured trace capture | Host execution by default; not a sandbox |
| Diagnosis | Coverage labels, revision questions, SQLite history | Requires supplied observations; no automatic patch |
| Evolution | Staged candidates, test gate, oracle gate, validation selection, lineage | Not a full autonomous agent platform |
| Verifier | Persistent executable assertions and escalation | Assertions run on the host; count is not difficulty |
| Oracle | Optional two-container Docker protocol separating skill and hidden tests | Docker shares the host kernel; not a security boundary |
| Model integration | OpenAI-compatible adapter and five-role experimental pipeline | Live provider and Docker flows are not verified in this environment |
| Ecosystem | Registry, events, crossover, environments, contracts, introspection | Explicit opt-in workflows; no scheduler or co-evolution |
| Cross-platform | UTF-8-safe subprocesses, LF-normalized generated files, Windows CI | Docker flows require a local trusted image |

See the feature-by-feature [implementation status](docs/IMPLEMENTATION_STATUS.md) for the exact gaps.

