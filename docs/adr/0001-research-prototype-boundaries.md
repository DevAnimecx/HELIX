# 0001: Ship as a research prototype with explicit trust boundaries

- **Status:** Accepted
- **Date:** 2026-12-06
- **Deciders:** Adarsh Kushwah

## Context

HELIX explores observable, evidence-guided skill evolution. The interesting
research questions are selection quality, diagnosis, lineage, and evaluation.
Building a hardened multi-tenant runtime first would delay those experiments and
would require infrastructure that a small prototype cannot honestly claim to
provide. At the same time, an agent framework that executes generated code is
dangerous if users mistake a demo for a sandbox.

## Decision

Ship HELIX as a **research prototype**:

- host execution is the default and is documented as trusted-workloads only;
- Docker execution is optional defense-in-depth, not a security boundary;
- README, security policy, implementation status, and release notes state the
  limitations without benchmark or safety claims;
- deterministic tests and gates decide candidate acceptance, not model review.

## Consequences

- The project is usable on a developer workstation without privileged setup.
- HELIX cannot be offered as a safe service for hostile or mutually untrusted
  workloads.
- Production adoption requires an independently secured worker and oracle
  service, credential isolation, audit logging, and an independent review.
- Documentation must stay coupled to behavior; every new execution path needs an
  explicit trust-boundary update.
