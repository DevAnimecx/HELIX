# 0004: Treat state durability as best-effort

- **Status:** Accepted
- **Date:** 2026-12-06
- **Deciders:** Adarsh Kushwah

## Context

HELIX records evolution state in JSON, SQLite, package directories, and Git
refs. A transactional design spanning all of them would be a substantial
project. Pretending the current writes are crash-consistent would make results
harder to reproduce and could cause users to trust a corrupted workspace.

## Decision

Document and test the current behavior rather than claim more:

- `frontier.json` is replaced atomically per file using a temporary sibling and
  `os.replace`;
- SQLite stores commit per operation and are closed through context managers;
- branch packages, `.helix` metadata, verifier state, and the scaffold use
  direct writes and are not crash-atomic;
- the engine assumes a single writer and does not coordinate JSON, package
  directories, SQLite, and Git refs in one transaction;
- recovery is manual, and [ATOMIC_STATE.md](../ATOMIC_STATE.md) lists the exact
  limits.

## Consequences

- The prototype remains simple and inspectable.
- Users must back up workspaces and validate retained packages after a crash.
- Multi-process use is unsupported.
- A production design needs a state manifest, locking, fsync/durability policy,
  crash recovery, and cross-store consistency. Those are roadmap items, not
  present guarantees.
