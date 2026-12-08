<div align="center">

<img src="docs/assets/helix-banner.svg" alt="HELIX — observable, evidence-guided skill evolution" width="100%">

# HELIX

**An experimental framework for observable, evidence-guided skill evolution.**

[![CI](https://github.com/DevAnimecx/HELIX/actions/workflows/ci.yml/badge.svg)](https://github.com/DevAnimecx/HELIX/actions/workflows/ci.yml)
[![CodeQL](https://github.com/DevAnimecx/HELIX/actions/workflows/codeql.yml/badge.svg)](https://github.com/DevAnimecx/HELIX/actions/workflows/codeql.yml)
[![Release](https://img.shields.io/github/v/release/DevAnimecx/HELIX)](https://github.com/DevAnimecx/HELIX/releases)
[![Python 3.12+](https://img.shields.io/badge/python-3.12%2B-3776ab.svg)](https://www.python.org/downloads/)
[![License: MIT](https://img.shields.io/badge/license-MIT-22c55e.svg)](LICENSE)

**This Is by Adarsh Kushwah.** Created and maintained by [Adarsh Kushwah](https://github.com/DevAnimecx).

[Quick start](#quick-start) · [Analysis](docs/PROJECT_ANALYSIS.md) · [Skill guide](docs/SKILL_GUIDE.md) · [CLI reference](docs/CLI_REFERENCE.md) · [Architecture](docs/ARCHITECTURE.md) · [Roadmap](docs/IMPLEMENTATION_STATUS.md) · [Atomic state](docs/ATOMIC_STATE.md) · [ADRs](docs/adr/README.md) · [Contributing](CONTRIBUTING.md) · [Governance](GOVERNANCE.md) · [Support](SUPPORT.md) · [Security](SECURITY.md)

</div>

> [!WARNING]
> **HELIX is a research prototype, not a production autonomous-agent platform.**
> Generated code, skill tests, and verifier assertions run on the host by default. The optional Docker worker and oracle are defense-in-depth, not a hardened multi-tenant sandbox. Do not use untrusted skills, model output, production secrets, or sensitive data. Read [SECURITY.md](SECURITY.md) and [Implementation status](docs/IMPLEMENTATION_STATUS.md) first.

**0.1.1 is a large update to the 0.1.0 baseline.** It adds fsynced atomic JSON
writes, a workspace single-writer lock and recovery command, engine-level
routing and typed environment context, explicit adapter response schemas with
bounded retries, and a descriptive paired benchmark harness. See the
[changelog](CHANGELOG.md) for the full list and limits.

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
| Oracle | Optional two-container Docker protocol separating skill and hidden tests | Protocol exercised on Linux CI; Docker shares the host kernel and is not a security boundary |
| Model integration | OpenAI-compatible adapter and five-role experimental pipeline with response schemas, response-size caps, and bounded transient retries | Live provider flows require credentials and are not tested in CI |
| Ecosystem | Registry, events, crossover, environments, contracts, introspection, deterministic routing | Explicit opt-in workflows; no scheduler or co-evolution |
| State integrity | Fsynced atomic JSON writes, strict frontier validation, workspace lock, read-only status with an optional failure exit code, and conservative recovery | Not one cross-store transaction; local lock only |
| Cross-platform | UTF-8-safe subprocesses, LF-normalized generated files, Windows CI | Docker flows require a daemon and a trusted local image |

See the feature-by-feature [implementation status](docs/IMPLEMENTATION_STATUS.md) for the exact gaps.

## Quick start

### Requirements

- Python **3.12+**
- Git
- pytest (installed through the development extra)
- A Unix-like shell for the examples below; PowerShell equivalents are shown where useful
- Optional: Docker with a trusted local image containing Python and pytest for the oracle
- Optional: an OpenAI-compatible Chat Completions endpoint for the experimental adapter

```bash
git clone https://github.com/DevAnimecx/HELIX.git
cd HELIX
python -m venv .venv
source .venv/bin/activate          # Windows: .venv\Scripts\Activate.ps1
python -m pip install -e ".[dev]"
python -m pytest -q
```

Run the quality gates locally:

```bash
python -m ruff check .
python -m ruff format --check .
python -m pytest --cov=helix --cov-report=term-missing
python -m build
```

### Create and run a skill

```bash
helix create greeting --root skills
helix validate skills/greeting
helix run skills/greeting --input '{"text":"Hello HELIX"}'
helix test skills/greeting
```

The scaffold is an intentionally small **echo** example. It reads a JSON object from standard input and writes a JSON object to standard output. It is not an automatically generated solution to an arbitrary task. Start adapting it with the [skill authoring guide](docs/SKILL_GUIDE.md).

### Run the deterministic evolution demo

```bash
helix-demo --workspace ./helix-demo-workspace
```

Use a **new, empty workspace** each time. The demo creates a deliberately faulty echo skill, observes a case-preservation failure, stages a repair, runs the test gate, and validates the result on separate held-out inputs. The oracle is local and visible. This is a reproducible integration demonstration, not a benchmark or a general model-based agent.

Expected shape:

```json
{
  "before_pass_rate": 0.0,
  "after_pass_rate": 1.0,
  "training_oracle": "FAIL",
  "note": "Demonstration oracle is local, visible, and not isolated."
}
```

## How it works

1. **Package.** A skill directory contains `SKILL.md`, `prompts/`, `scripts/run.py`, `tests/`, `meta/`, and `.helix/` state.
2. **Execute.** HELIX runs `scripts/run.py` with JSON stdin and captures a trace containing input, output, stdout, stderr, return code, timing, and timeout status.
3. **Observe.** An adapter maps the trace to `FOLLOW`, `NOT_FOLLOW`, or `NOT_COVERED` labels for each instruction. The judge never receives the oracle verdict.
4. **Diagnose.** Deterministic revision questions are derived from labels and, when supplied, a pass/fail verdict.
5. **Propose.** A candidate must target a mutable file and cite observed evidence. The engine does not trust model output.
6. **Stage.** The candidate is applied to a temporary copy of the package. Instruction IDs, package validation, and the skill test gate must pass.
7. **Select.** Only a strict improvement on held-out validation tasks—without a training regression—is retained as a child branch.
8. **Record.** Frontier state, strategy observations, and optional Git snapshots preserve lineage. Runtime directories and JSON remain the source of truth.

## Repository layout

```text
HELIX/
├── helix/                         # Python package
│   ├── core.py                    # Parser, scaffold, executor, test gate, Git helper
│   ├── diagnostics.py             # Coverage labels, revision questions, SQLite memory
│   ├── verifier.py                # Assertion registry and Docker-backed oracle
│   ├── evolution.py               # Candidate staging, selection, frontier, lineage
│   ├── ecosystem.py               # Registry, contracts, environments, crossover
│   ├── workflows.py               # Opt-in crossover, dreaming, pairing, sharing
│   ├── openai_adapter.py          # OpenAI-compatible model adapter
│   ├── meta_pipeline.py           # Five-role experimental model pipeline
│   ├── state.py                   # Atomic writes, workspace lock, inspection and recovery
│   ├── schemas.py                 # Adapter response validation
│   ├── routing.py                 # Deterministic hierarchy routing
│   ├── selection.py               # Budget, Pareto, and plateau primitives
│   ├── conditions.py              # Declarative activation conditions
│   ├── worker.py                  # Optional Docker worker
│   ├── gitstore.py                # Bare-repository snapshots
│   ├── demo.py                    # Deterministic local demonstration
│   └── live.py                    # Experimental real-provider command
├── examples/
│   ├── echo/                      # Example skill package
│   ├── live/                      # Public task and oracle-test format
│   └── routing/                   # Example hierarchy
├── tests/                         # Project test suite, including opt-in Docker E2E
├── docs/                          # Analysis, architecture, CLI, ADRs, state durability, status
├── benchmarks/                    # Primitive microbenchmarks and paired statistics harness
├── scripts/                       # Documentation link checker
├── docker/                        # Minimal image for opt-in integration tests
├── .github/                       # CI, CodeQL, issue and PR templates
├── CONTRIBUTING.md
├── CODE_OF_CONDUCT.md
├── GOVERNANCE.md
├── SUPPORT.md
├── CHANGELOG.md
├── CITATION.cff
├── SECURITY.md
├── LICENSE
└── pyproject.toml
```

## Skill package format

```text
skills/my_skill/
├── SKILL.md               # 5–25 EARS-style instruction blocks
├── prompts/               # system.md and context.md
├── scripts/run.py         # JSON stdin → JSON stdout
├── tests/                 # pytest tests for the skill
├── coverage/              # Reserved for coverage artifacts
├── meta/                  # Five meta-agent prompt files
└── .helix/                # Package-local state and lineage metadata
```

Example instruction:

```text
INSTR-greeting-001
WHEN the input contains a text value
THE SKILL SHALL return the input text
CONSTRAINT: preserve the input text exactly
OUTPUT: a JSON object containing the result
```

The parser enforces instruction counts, IDs, ordering, and a conservative "no compound behavior" heuristic. It cannot prove that the natural-language condition is observable or that the behavior is atomic. See the [skill authoring guide](docs/SKILL_GUIDE.md) for the exact grammar and limitations.

## CLI

```bash
helix --version
helix create NAME --root skills
helix validate skills/NAME
helix run skills/NAME --input '{"text":"hello"}'
helix test skills/NAME
helix diagnose skills/NAME --trace @trace.json --observations @labels.json --wrong
helix verify verifier.json --input '{"text":"a"}' --output '{"result":"a"}'
helix route examples/routing/hierarchy.json --task "clean csv data"
helix workspace status ./helix-workspace
helix workspace recover ./helix-workspace --apply
helix ecosystem stress --input '{"text":"Hi"}'
helix ecosystem pair --workspace ./ws --producer a --consumer b --input '{"text":"hi"}' --contract @contract.json
helix branch init --repo skills
helix branch commit --repo skills --name "initial skill"
helix branch create --repo skills --name skill-NAME
helix branch list --repo skills
```

JSON arguments can be supplied inline or with `@path/to/file.json`. See the full [CLI reference](docs/CLI_REFERENCE.md).

> `helix branch` is a standalone Git helper. The evolution engine stores runtime copies and Git snapshots in a separate bare `history.git` repository. They are not automatically synchronized.

## Experimental real-provider workflow

The experimental adapter runs five separately prompted roles through an OpenAI-compatible endpoint. Deterministic tests and validation—not model review—decide candidate acceptance.

```bash
export HELIX_API_KEY='YOUR_KEY'    # Set locally; never commit this value
export HELIX_MODEL='YOUR_MODEL'
# Optional: export HELIX_BASE_URL='https://your-provider.example/v1'

helix-live \
  --skill skills/greeting \
  --workspace ./helix-workspace \
  --tasks examples/live/tasks.json \
  --oracle-tests /absolute/path/to/private-tests \
  --oracle-image your-local-image:tag \
  --iterations 1 \
  --acknowledge-host-code-execution
```

The oracle image must already exist locally and contain Python and pytest. Oracle tests must live outside the skill directory. The public sample in `examples/live/` documents the expected `/task/input.json` and `/task/output.json` paths; it is not a hidden benchmark.

The API sends task instructions and traces to the selected provider, which may charge for calls or retain data under its own terms. `--max-model-requests` limits requests within a run. `--max-reported-tokens` stops subsequent requests once reported usage reaches the threshold, but cannot prevent an individual call from exceeding it and cannot enforce a cap if the provider omits usage. Metadata-only call events are written to `events.jsonl`; no currency cost is calculated.

**By default, model-generated candidate code and assertions execute outside Docker on the host.** `--worker-image` runs candidate execution and tests in Docker, but that is not a hardened security boundary. Do not use this flow with untrusted input or sensitive resources.

## Reliability and cross-platform notes

- Subprocesses use UTF-8 explicitly, so Unicode survives Windows pipes as well as Unix consoles.
- Generated files use UTF-8 with LF newlines for reproducible packages and hashes.
- Verifier assertions run through the active interpreter (`sys.executable`), not a hard-coded `python3`.
- Published insight hashes normalize line endings before comparison, avoiding false stale-base failures across platforms.
- Engine-written JSON uses a same-directory temporary file, `fsync`, and `os.replace`; a `.helix.lock` enforces one local writer, and `helix workspace status` reports integrity issues without modifying state.
- CI runs the suite on Linux and Windows across supported Python versions, plus Ruff, mypy, an 85% coverage floor, documentation link checks, dependency audit, SBOM generation, and CodeQL.
- The default test suite uses local or in-memory fakes and requires neither Docker nor provider credentials. An opt-in Docker suite (`python -m pytest -m docker`) builds a minimal local image and verifies the worker and two-container oracle end to end; Linux CI runs it.
- JSON, SQLite, package files, and Git refs are still not one transaction. The lock and recovery command reduce common failure modes but do not provide crash-consistent multi-store commits. See [state durability](docs/ATOMIC_STATE.md).

## Project status

The Phase 1 substrate and portions of Phases 2–7 exist as prototypes. HELIX does **not** yet deliver the full product vision. In particular, it lacks:

- a hardened isolated runtime and independent oracle service;
- general autonomous root-cause analysis and patching;
- isolated and independently verified agent orchestration;
- fully transactional Git-backed evolution;
- a final unbiased evaluation set distinct from repeated tuning;
- automatic ecosystem scheduling and co-evolution;
- production observability, access control, and cost enforcement.

There is no claim that benchmark, safety, or latency targets have been met. The `benchmarks/` harness includes primitive microbenchmarks and a descriptive paired comparison with bootstrap intervals; neither establishes a research result nor a statistically significant improvement. Read the [feature-by-feature status and roadmap](docs/IMPLEMENTATION_STATUS.md) before adopting or extending HELIX.

## Contributing

Contributions are welcome, especially failure-path tests, cross-platform fixes, documentation corrections, and isolation improvements. Please read [CONTRIBUTING.md](CONTRIBUTING.md), [GOVERNANCE.md](GOVERNANCE.md), the [release process](docs/RELEASING.md), and [CODE_OF_CONDUCT.md](CODE_OF_CONDUCT.md). Usage questions belong in [SUPPORT.md](SUPPORT.md); security issues should follow [SECURITY.md](SECURITY.md), not a public issue.

## License

Released under the [MIT License](LICENSE). © 2026 Adarsh Kushwah.

## Author

**Adarsh Kushwah** — creator and maintainer.

- GitHub: [@DevAnimecx](https://github.com/DevAnimecx)
- Repository: [github.com/DevAnimecx/HELIX](https://github.com/DevAnimecx/HELIX)

If you use HELIX in research, see [CITATION.cff](CITATION.cff).

## Disclaimer

HELIX is experimental software. Run it only on trusted inputs and non-sensitive systems. Do not rely on it for security-critical or production decisions without independent review, isolation, and testing.
