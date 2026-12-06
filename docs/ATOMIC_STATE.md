# State durability and atomicity

HELIX is a research prototype. It stores runtime state in several formats and
does **not** provide a transactional, crash-consistent database across them.
This document records the current guarantees so callers do not mistake
best-effort writes for durability.

## Inventory

| State | Location | Current behavior | Crash/concurrency limit |
|---|---|---|---|
| Frontier index | `frontier.json` under the workspace | Written to a sibling `.tmp` file, then `os.replace` | Atomic per file on one filesystem; no `fsync`; one writer assumed |
| Branch packages | `packages/<branch>/` | Direct `shutil.copytree` and file writes | A crash can leave an incomplete branch directory |
| Package metadata | `.helix/*.json` inside branches | Direct `write_text` | Not individually atomic; may be partial after a crash |
| Verifier assertions | Caller-supplied `verifier.json` | Direct `write_text` | A crash during a write can truncate the file |
| Diagnosis memory | `memory.sqlite` | SQLite connection, explicit commit per operation | Per-database transaction; no cross-database transaction |
| Strategy library | `strategies.sqlite` | SQLite connection, explicit commit per operation | Per-database transaction; no cross-database transaction |
| Ecosystem registry | `registry.sqlite` | SQLite connection, explicit commit per operation | Per-database transaction; no cross-database transaction |
| Git snapshots | `history.git` (bare repository) | One commit and one ref update per snapshot | Git refs are updated atomically per ref; package files, JSON, and refs are not coordinated |
| Skill scaffold | Output skill directory | Direct creation and writes | A failure can leave a partial scaffold; remove it before retrying |

Tests use context managers for `Memory` and `StrategyStore`; `Helix` closes its
strategy store in `close()`/`__exit__`. Callers that construct `Memory`,
`StrategyStore`, or `Registry` directly must close them. `Helix` validates an
existing `frontier.json` before opening its SQLite store, so invalid state does
not leak a connection.

## What is not guaranteed

- **No global transaction.** Accepting a candidate can update a package
  directory, `.helix` metadata, SQLite strategy rows, `frontier.json`, and Git
  refs in sequence. A crash between steps can leave them inconsistent.
- **No `fsync`.** `os.replace` atomicity protects readers from a partially
  written JSON document, but it does not guarantee that the result survives an
  operating-system or power failure.
- **No multi-process locking.** The evolution engine assumes a single writer.
  Two processes sharing a workspace can overwrite each other's frontier state.
- **No automatic repair.** There is no recovery daemon, journal replay, or
  state manifest. Recovery is manual and best-effort.

## Recovery guidance

1. Stop the process and preserve logs before retrying.
2. Treat the workspace as untrusted; do not execute a branch whose files look
   incomplete.
3. Validate retained packages with `helix validate` and re-run their tests.
4. Remove only the clearly incomplete staging or branch directory you intended
   to abandon. Keep a backup of `frontier.json` and SQLite files first.
5. If the frontier index is unreadable, restore a known-good copy rather than
  guessing at branch state.

Durable transactions, locking, checksums, and recovery tooling remain roadmap
work, not current behavior. See [Implementation status](IMPLEMENTATION_STATUS.md)
and [ADR 0004](adr/0004-best-effort-state.md).
