# Security policy

HELIX is a **research prototype**, not a secure autonomous-agent runtime or a hardened sandbox.

## Supported versions

| Version | Supported |
|---|---|
| `0.1.1` | Security fixes on a best-effort basis |
| `0.1.0` | Superseded; upgrade before reporting |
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
- **Optional Docker is not a sandbox.** The worker and oracle use network-disabled, read-only containers with dropped capabilities and resource limits, but Docker shares the host kernel and daemon. Linux CI exercises the protocol against a disposable local image; other hosts remain unverified, and neither layer protects against kernel, daemon, or image compromise.
- **Oracle isolation is limited.** The oracle executes the skill and hidden tests in separate containers and passes only JSON input/output to the grader. The rest of the pipeline, secrets, and the host remain accessible.
- **Model output is untrusted.** Instructions, traces, and provider responses may contain prompt injection or malicious code. The adapter omits `Task.oracle_test`, but this is an interface restriction, not an information-flow guarantee.
- **Secrets can leak through traces.** Inputs, outputs, logs, branch histories, provider payloads, and SQLite state may contain sensitive data. Do not use production credentials or private data.
- **No strong spending cap.** `--max-reported-tokens` checks reported usage between calls; it cannot prevent a single oversized call or enforce a cap when a provider omits usage.
- **No production controls.** There is no access control, audit trail, secret vault, multi-tenant isolation, incident-response process, or independent security review.
- **Best-effort state.** Engine-written JSON is replaced atomically per file and a local workspace lock enforces one writer, but `frontier.json`, SQLite stores, branch packages, verifier state, and Git refs are not one transaction. A crash, a forced unlock, or a writer that bypasses the lock can leave a workspace inconsistent. See [state durability](docs/ATOMIC_STATE.md).

## Hardening guidance

If you experiment with untrusted code:

1. Use a disposable VM or a dedicated, isolated machine—not your workstation.
2. Run only inside a separately secured container/VM boundary with no host mounts, no network, and strict resource limits.
3. Keep hidden oracle tests and credentials outside the skill tree and outside the model context.
4. Use a dedicated provider key with a hard external budget and minimal permissions.
5. Treat all generated artifacts, logs, and databases as sensitive.
6. Review every candidate diff and every test before execution.
7. Disable Git snapshotting or other persistence if branch contents may contain secrets.

## Scope

In scope: parser validation bypasses, path traversal, unsafe file writes, oracle/test leakage, command injection in HELIX-owned code, credential exposure, and dependency or CI weaknesses.

Out of scope: risks already documented as inherent prototype limitations (for example, running untrusted code on the host by choice), vulnerabilities in Docker or the host kernel, provider-side behavior, and social engineering.

## Disclosure

This policy follows coordinated disclosure. The maintainer will make a reasonable effort to credit reporters who wish to be named. Do not publish exploit details before a fix or mitigation is available.
