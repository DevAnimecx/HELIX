# State durability and atomicity

HELIX is a research prototype. It stores runtime state in several formats and
does **not** provide a transactional, crash-consistent database across them.
This document records the current guarantees so callers do not mistake
best-effort writes for durability.

## Inventory

| State | Location | Current behavior | Crash/concurrency limit |
|---|---|---|---|
| Frontier index | `frontier.json` under the workspace | Serialized to a same-directory temporary file, flushed, `fsync`ed, then `os.replace` | Atomic per file on one filesystem; no cross-file transaction |
| Branch packages | `branches/<branch>/` | Direct `shutil.copytree` and file writes | A crash can leave an incomplete branch directory |
| Package metadata | `.helix/*.json` inside branches | Fsynced atomic replacement for engine-written JSON | A multi-file update is still not one transaction |
| Verifier assertions | Caller-supplied `verifier.json` | Fsynced atomic replacement | The surrounding assertion set can still span several writes |
| Diagnosis memory | `memory.sqlite` | SQLite connection, explicit commit per operation | Per-database transaction; no cross-database transaction |
| Strategy library | `strategies.sqlite` | SQLite connection, explicit commit per operation | Per-database transaction; no cross-database transaction |
| Ecosystem registry | `registry.sqlite` | SQLite connection, explicit commit per operation | Per-database transaction; no cross-database transaction |
| Git snapshots | `history.git` (bare repository) | One commit and one ref update per snapshot | Git refs are updated atomically per ref; package files, JSON, and refs are not coordinated |
| Workspace lock | `.helix.lock` under the workspace | Exclusive file creation with PID, token, host, and timestamp | Best-effort single-writer guard, not a security boundary; stale files require explicit recovery |
| Skill scaffold | Output skill directory | Direct directory creation; file contents use atomic replacement | A failure can leave a partial scaffold; remove it before retrying |

Tests use context managers for `Memory` and `StrategyStore`; `Helix` closes its
strategy store and releases the workspace lock in `close()`/`__exit__`. Callers
that construct `Memory`, `StrategyStore`, or `Registry` directly must close them.
`Helix` validates an existing `frontier.json` before opening its SQLite store, so
invalid state does not leak a connection or hold the lock.

New atomic replacements are owner-only (`0600`). The optional Docker worker and
oracle run as the invoking POSIX user (and `nobody` on Windows), so they can
read package files without world-readable permissions. Temporary files are
created exclusively in the destination directory and are never world-writable.

## Workspace lock and recovery

`Helix` acquires `.helix.lock` by default. A second engine pointed at the same
workspace raises `WorkspaceLocked` instead of overwriting frontier state.
`lock_workspace=False` exists for read-only or single-process test setups; it
does not make concurrent writers safe.

`WorkspaceLock.acquire(timeout=..., poll_interval=...)` can wait for a live
owner. `HelixConfig.lock_timeout` defaults to `0` (fail fast), and
`HelixConfig.lock_poll_interval` defaults to `0.1` seconds. Waiting does not
make the lock authoritative or distributed; a stale lock still requires explicit
recovery.

On startup, `Helix` validates `frontier.json` before using it: entries must be
objects with unique, path-safe branch names; branch paths must resolve under the
workspace `branches/` directory; generations must be non-negative integers;
scores must be finite; and history must be a list of objects. Invalid state is
rejected with `Invalid frontier state` instead of being partially loaded.

`helix workspace status PATH` reports, without modifying anything:

- whether the lock exists and whether its recorded PID appears alive;
- whether `frontier.json` parses and how many branches it lists;
- whether branch names and paths are duplicated across frontier entries;
- whether each branch directory exists and passes package validation;
- branch directories under `branches/` that `frontier.json` does not reference;
- leftover `*.tmp` files and a `history.git` presence check.

Orphaned branch directories are reported as warnings, not deleted automatically;
they may be pre-registration leftovers or evidence of an interrupted write.

`helix workspace recover PATH --apply` removes leftover temporary files and
marks branches whose directories are missing as `missing` (or whose packages no
longer validate as `invalid`). It does not rewrite invalid frontier JSON, invent
branch entries, or repair SQLite/Git state. A live lock blocks recovery; a lock
whose recorded process is gone requires `--break-stale-lock`. PID reuse means
the stale check is diagnostic, not authoritative.

## What is not guaranteed

- **No global transaction.** Accepting a candidate can update a package
  directory, `.helix` metadata, SQLite strategy rows, `frontier.json`, and Git
  refs in sequence. A crash between steps can leave them inconsistent.
- **No cross-file atomicity.** Each JSON document is replaced atomically, but a
  group of related documents is not. A crash after the first successful write
  can leave a mix of old and new records.
- **No power-loss guarantee on every platform.** Writes are flushed and
  `fsync`ed before replacement, and directories are fsynced on POSIX where
  supported. Storage hardware, filesystems, and Windows semantics can still
  lose recently acknowledged data.
- **No distributed lock.** The lock is local-file based. It does not coordinate
  machines, containers, or network filesystems with unreliable exclusive-create
  semantics.
- **No automatic repair.** There is no recovery daemon, journal replay, or state
  manifest. `workspace recover` is an explicit, conservative command.
- **No transactional Git/package coupling.** A Git snapshot can exist for a
  branch directory that was later modified or removed.

## Recovery guidance

1. Stop the process and preserve logs before retrying.
2. Run `helix workspace status PATH` and treat the workspace as untrusted.
3. Do not execute a branch whose files look incomplete.
4. Run `helix workspace recover PATH --apply` to clear temporary files and mark
   obviously missing branches. Use `--break-stale-lock` only after confirming the
   recorded owner is gone.
5. Validate retained packages with `helix validate` and re-run their tests.
6. If the frontier index is unreadable, restore a known-good copy rather than
   guessing at branch state. Keep a backup of `frontier.json` and SQLite files
   first.

Full cross-store transactions, checksums, and a write-ahead journal remain
roadmap work, not current behavior. See
[Implementation status](IMPLEMENTATION_STATUS.md) and
[ADR 0004](adr/0004-best-effort-state.md).
