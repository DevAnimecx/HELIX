# Governance

HELIX is a small research project. This document describes how decisions are
made today rather than an aspirational foundation structure.

## Maintainer

**Adarsh Kushwah** ([@DevAnimecx](https://github.com/DevAnimecx)) is the creator
and sole maintainer. The maintainer reviews pull requests, manages releases,
triages security reports, and has final responsibility for scope and
documentation accuracy.

## Decision making

- Routine fixes and documentation changes are decided through pull-request
  review.
- Changes to trust boundaries, execution defaults, oracle behavior, state
  durability, or public claims require an architecture decision record in
  [`docs/adr/`](docs/adr/README.md).
- The maintainer may decline changes that imply safety, benchmark, or
  production-readiness guarantees the project cannot substantiate.
- Disagreements are resolved by discussing evidence in the relevant issue or
  pull request. There is no steering committee or voting process.

## Contributions

Contributions are welcome under the [MIT License](LICENSE) and the
[Code of Conduct](CODE_OF_CONDUCT.md). See [CONTRIBUTING.md](CONTRIBUTING.md)
for the quality gate. A contribution is accepted when:

1. the problem and behavior change are clear;
2. tests cover success and failure paths;
3. documentation and status claims remain accurate;
4. CI, type checking, coverage, documentation links, and security checks pass;
5. the change does not broaden trust claims without independent evidence.

## Releases

- Versions follow semantic versioning for a `0.x` research project. Minor
  releases may include breaking changes; they are called out in the changelog.
- Releases are cut from `main` after required checks pass, tagged, and published
  with built distributions and checksums. The full checklist is in
  [docs/RELEASING.md](docs/RELEASING.md).
- `main` is protected. The launch baseline (`v0.1.0`) is preserved as a tag.
- Release cadence is best-effort and depends on reviewed changes.

## Security and support

Security reports use GitHub private vulnerability reporting as described in
[SECURITY.md](SECURITY.md). General support expectations are in
[SUPPORT.md](SUPPORT.md). There is no bug bounty or guaranteed response time.

## Bus factor and continuity

The project currently has a single maintainer. If maintainership changes, this
document and `CODEOWNERS` must be updated in the same pull request. Forks are
permitted by the license; users who need stronger continuity should retain their
own copies and pin released artifacts.
