# Contributing to HELIX

Thanks for helping improve HELIX. This is an experimental research prototype. Changes should preserve the project's honest status documentation and should never imply that untrusted code is safely isolated.

By participating, you agree to follow the [Code of Conduct](CODE_OF_CONDUCT.md). Support expectations are described in [SUPPORT.md](SUPPORT.md); project decisions and release policy are in [GOVERNANCE.md](GOVERNANCE.md).

## Development setup

```bash
git clone https://github.com/DevAnimecx/HELIX.git
cd HELIX
python -m venv .venv
source .venv/bin/activate          # Windows: .venv\Scripts\Activate.ps1
python -m pip install -e ".[dev]"
```

Run the full quality gate:

```bash
python -m ruff check .
python -m ruff format --check .
python -m mypy helix
python -m pytest -q -m "not docker" --cov=helix --cov-report=term-missing
python scripts/check_links.py
python benchmarks/benchmark.py --iterations 3
python -m build
```

Python 3.12+ and Git are required. CI runs Linux and Windows on Python 3.12, 3.13, and 3.14, plus Ruff, mypy, coverage, documentation links, dependency audit, SBOM generation, Docker integration tests, and CodeQL. Docker tests are opt-in locally: `python -m pytest -m docker` (requires a running daemon; the test builds its own minimal image). Individual skill tests can be run with `helix test path/to/skill`.

## Before opening a pull request

1. Describe the problem, the proposed behavior, and any security or compatibility effects.
2. Add focused tests, including failure paths and edge cases; run the full suite.
3. Update the README, architecture, skill guide, CLI reference, or status table when behavior or scope changes.
4. Keep secrets, sensitive traces, private oracle tests, credentials, and local runtime state out of commits.
5. Clearly identify mocked tests, live-service tests, and required external infrastructure.
6. Keep changes focused. Never execute untrusted generated code on a contributor's host.
7. Confirm that generated files remain UTF-8/LF and that new subprocesses handle Unicode on Windows.

## Code style

- Format and lint with Ruff. Configuration lives in `pyproject.toml`.
- Prefer small, explicit functions and deterministic behavior.
- Validate data at trust boundaries; do not silently coerce untrusted values.
- Fail closed when an oracle or execution backend is unavailable.
- Keep public docs candid about limitations and unverified paths.
- Add docstrings for non-obvious invariants or security properties.

## Commit messages

Use short imperative subjects, optionally with a conventional prefix:

```text
fix(core): force UTF-8 for subprocess pipes
test(workflows): cover cross-platform insight hashes
docs: document Docker oracle limitations
chore(ci): add Windows to the test matrix
```

Keep each commit reviewable. Do not rewrite public history without coordination.

## Reporting issues

Use the issue templates for bugs and feature requests. For security vulnerabilities, follow [SECURITY.md](SECURITY.md) and use GitHub private vulnerability reporting. Do not publish vulnerability details or secrets in a public issue.

## Licensing

By contributing, you agree that your contribution is licensed under the repository's [MIT License](LICENSE). Do not submit code you cannot license under those terms.
