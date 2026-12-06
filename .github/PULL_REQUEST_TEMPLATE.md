## Summary

<!-- What problem does this change solve? Link issues with "Closes #123". -->

## Changes

<!-- Bullet the important implementation details. -->

## Verification

- [ ] `python -m ruff check .`
- [ ] `python -m ruff format --check .`
- [ ] `python -m mypy helix`
- [ ] `python -m pytest -q -m "not docker" --cov=helix --cov-report=term-missing`
- [ ] `python scripts/check_links.py`
- [ ] `python -m pytest -m docker` (if Docker paths changed)
- [ ] `python -m build` (if packaging changed)
- [ ] Added or updated tests for new behavior and failure paths
- [ ] Updated documentation/status where scope or behavior changed

## Security and evaluation impact

<!-- Does this execute untrusted code, change isolation, touch secrets, alter persistence, or make a performance/safety claim? -->

## Compatibility

<!-- Windows/macOS/Linux, Python versions, optional Docker/provider paths. -->
