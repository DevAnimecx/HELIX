# Release process

This checklist describes how HELIX releases are cut. It is intentionally manual
and conservative: the project is a research prototype with no guaranteed release
cadence.

## 1. Prepare the release branch

1. Start from protected `main` and create a release branch.
2. Update the version in `pyproject.toml`, `helix/__init__.py`, `CITATION.cff`,
   and any versioned asset such as `docs/assets/helix-banner.svg`.
3. Move `[Unreleased]` changelog entries into a dated version section and update
   the comparison links.
4. Update README, implementation status, security policy, and support tables for
   the new supported version.
5. Open a pull request and wait for all required checks.

## 2. Verify the candidate

Run the same gates as CI on the release candidate:

```bash
python -m pip install -e ".[dev]"
python -m ruff check .
python -m ruff format --check .
python -m mypy helix
python -m pytest -q -m "not docker" --cov=helix --cov-report=term-missing
python scripts/check_links.py
python benchmarks/benchmark.py --iterations 3
python -m build
python -m twine check dist/*
```

Run `python -m pytest -m docker` when a Docker daemon is available. Confirm that
the default suite, Docker E2E job, dependency audit/SBOM job, documentation job,
and CodeQL are green. Do not release from a red branch.

## 3. Build distributable artifacts

Build from a clean checkout of the release tag candidate, not from a working tree
with untracked files:

```bash
python -m build
python -m twine check dist/*
```

Generate `SHA256SUMS` from the wheel and source distribution and verify it before
upload. The wheel must include `helix/py.typed`; inspect it if packaging changed.

## 4. Tag and publish

1. Create an annotated tag on the reviewed commit:
   `git tag -a vX.Y.Z -m "HELIX X.Y.Z"`.
2. Push the tag.
3. Create a GitHub release from that tag with:
   - a short summary and the changelog section;
   - explicit research-prototype and trust-boundary warnings;
   - the wheel, source distribution, and `SHA256SUMS`;
   - the verified test/CI statement for that commit.
4. Download the published assets into a temporary directory and re-check the
   checksums and links.

## 5. After release

- Confirm `main` still points at the intended baseline and that the release tag
  points to a commit on `main`.
- Update required branch-protection checks when workflow jobs change.
- Keep Dependabot pull requests rebased against the active development branch.
- Do not publish to PyPI until the `helix` import/console-script namespace
  collision is resolved and a separate distribution plan is approved.
- Announce only the capabilities actually verified for that release. Never turn
  a green CI run into a safety, benchmark, or production-readiness claim.

## Rollback

If an artifact is wrong, delete the GitHub release and tag, document the reason
in the issue/PR, fix the underlying cause, and repeat the checklist. Do not move
an already published tag silently; consumers may have pinned it.
