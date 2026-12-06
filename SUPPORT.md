# Support

HELIX is an experimental research prototype maintained on a best-effort basis.
There is no commercial support, service-level agreement, or guaranteed response
time.

## Where to ask

- **Usage questions and design discussion:** use [GitHub Discussions](https://github.com/DevAnimecx/HELIX/discussions).
- **Reproducible bugs and feature requests:** open an issue with the provided
  forms. Include the HELIX version, Python version, operating system, exact
  command, and a minimal reproduction. Redact secrets, traces, and private test
  content.
- **Security vulnerabilities:** follow [SECURITY.md](SECURITY.md) and use GitHub
  private vulnerability reporting. Do not open a public issue.
- **Code of conduct concerns:** follow [CODE_OF_CONDUCT.md](CODE_OF_CONDUCT.md).

## Before asking

1. Read the [README](README.md), [skill guide](docs/SKILL_GUIDE.md), and
   [implementation status](docs/IMPLEMENTATION_STATUS.md).
2. Confirm the limitation is not already documented. Host execution, lack of a
   hardened sandbox, unverified providers, and best-effort state are known
   boundaries, not bugs.
3. Run the smallest command that reproduces the problem and include its output.

## Supported versions

| Version | Support |
|---|---|
| `0.2.x` | Best-effort fixes and documentation corrections |
| `0.1.x` | Superseded; upgrade before reporting |
| Unversioned snapshots | Not supported |

## Scope

Maintainers may close reports that require a hardened multi-tenant runtime,
production incident response, provider account support, or verification against
private infrastructure. Contributions that improve reproducibility, failure-path
tests, cross-platform behavior, and honest documentation are welcome.
