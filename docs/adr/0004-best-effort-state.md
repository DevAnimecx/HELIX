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

- engine-written JSON (frontier, verifier state, package metadata, lineage,
  crossover, merge, and insight records) is written through a same-directory
  temporary file, flushed, `fsync`ed, and replaced with `os.replace`;
- SQLite stores commit per operation and are closed through context managers;
- branch package trees are copied and written directly; a multi-file package
  update is not one transaction;
- the engine holds a best-effort `.helix.lock` for its lifetime and refuses a
  second writer, but the lock does not coordinate machines or unreliable
  network filesystems;
- `helix workspace status` reports integrity issues read-only, and
  `helix workspace recover --apply` removes temporary files and marks missing
  or invalid branches without guessing at unreadable frontier JSON;
- JSON, package directories, SQLite, and Git refs are still not coordinated in
  one transaction;
- recovery remains explicit, and [ATOMIC_STATE.md](../ATOMIC_STATE.md) lists the
  exact limits.

## Consequences

- The prototype remains simple and inspectable.
- Readers no longer observe partially written engine JSON, and accidental
  concurrent engines fail fast instead of silently overwriting each other.
- Users must back up workspaces and validate retained packages after a crash.
- Multi-process and multi-machine use remain unsupported beyond the local lock.
- A production design needs a state manifest, cross-store journal, checksums,
  durable lock semantics, and automated recovery. Those are roadmap items, not
  present guarantees.
