# 0003: Keep Docker isolation optional and honest

- **Status:** Accepted
- **Date:** 2026-12-06
- **Deciders:** Adarsh Kushwah

## Context

Running candidate code on the host is convenient but unsuitable even for
semi-trusted experiments. A container worker improves defense-in-depth without
requiring a VM service. It is also easy to overstate: Docker shares the host
kernel and the daemon is privileged.

## Decision

Provide an optional Docker worker and a two-container oracle:

- the execution container mounts the skill but not hidden tests;
- the grader container mounts hidden tests and JSON input/output but not the
  skill;
- containers use `--network=none`, a read-only root, dropped capabilities,
  `no-new-privileges`, a non-root UID, PID/memory/CPU limits, and a small tmpfs;
- failures to start or run Docker raise infrastructure errors instead of
  producing a `FAIL` verdict;
- Linux CI builds a disposable image and exercises the worker and oracle end to
  end.

## Consequences

- Users get a practical extra layer when they have a trusted local image.
- HELIX still does not defend against kernel, daemon, or image compromise, and
  the host remains accessible to the Docker service.
- Hostile workloads require a disposable VM or an independently operated
  isolation service.
- The CI integration test validates the protocol, not security against a
  determined attacker.
