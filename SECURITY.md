# Security policy

HELIX is a **research prototype**, not a secure autonomous-agent runtime or a hardened sandbox.

## Supported versions

| Version | Supported |
|---|---|
| `0.1.x` | Security fixes on a best-effort basis |
| Older / unversioned snapshots | Not supported |

## Reporting a vulnerability

Please **do not open a public issue** for a vulnerability that could expose users, hosts, credentials, or hidden test data.

Use GitHub's private vulnerability reporting:

1. Open the repository's **Security** tab.
2. Select **Report a vulnerability** (GitHub Security Advisories).
3. Include a minimal reproduction, affected files/versions, impact, and any suggested mitigation.

If private reporting is unavailable, contact the maintainer, [@DevAnimecx](https://github.com/DevAnimecx), through a private channel listed on their GitHub profile. Never include live secrets, private oracle tests, or third-party personal data in a report.

There is no bug bounty or guaranteed response SLA. Reports will be acknowledged and triaged on a best-effort basis. Please allow time for a fix before public disclosure.

## What to know before running HELIX

- **Host execution by default.** Skill scripts, generated tests, and verifier assertions execute as the current host user. A subprocess is not a security boundary.
- **Optional Docker is not a sandbox.** The worker and oracle use network-disabled, read-only containers with dropped capabilities and resource limits, but Docker shares the host kernel and daemon. They have not been verified against a live Docker daemon in every environment and do not protect against kernel or daemon compromise.
- **Oracle isolation is limited.** The oracle executes the skill and hidden tests in separate containers and passes only JSON input/output to the grader. The rest of the pipeline, secrets, and the host remain accessible.
- **Model output is untrusted.** Instructions, traces, and provider responses may contain prompt injection or malicious code. The adapter omits `Task.oracle_test`, but this is an interface restriction, not an information-flow guarantee.
- **Secrets can leak through traces.** Inputs, outputs, logs, branch histories, provider payloads, and SQLite state may contain sensitive data. Do not use production credentials or private data.
- **No strong spending cap.** `--max-reported-tokens` checks reported usage between calls; it cannot prevent a single oversized call or enforce a cap when a provider omits usage.
- **No production controls.** There is no access control, audit trail, secret vault, multi-tenant isolation, incident-response process, or independent security review.

