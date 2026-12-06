# 0002: Separate observations from verdicts

- **Status:** Accepted
- **Date:** 2026-12-06
- **Deciders:** Adarsh Kushwah

## Context

An evolution loop can fail in two directions: it can treat a model's opinion as
proof of improvement, or it can let test outcomes leak into the context used to
propose edits. Both undermine the experiment. HELIX needs a clear distinction
between what was observed, what was proposed, and what was accepted.

## Decision

Keep these concepts separate in the data model and APIs:

- **Observations** (coverage labels, traces, failure descriptions) describe what
  happened and do not assert a verdict.
- **Proposals** are untrusted candidate edits supplied by an adapter. They must
  cite evidence and pass validation before staging.
- **Verdicts** come from deterministic gates: instruction/package validation,
  the skill test suite, an optional oracle, and held-out validation tasks.
- The model adapter receives summaries and excludes `Task.oracle_test`, while
  the deterministic engine remains authoritative.

## Consequences

- Model output cannot directly mark a candidate as accepted.
- Hidden test contents are not intentionally placed in model prompts, though
  traces and user inputs can still contain sensitive data; this is an interface
  restriction, not an information-flow proof.
- Some useful signals are unavailable to the proposer by design. Debugging may
  require inspecting verdicts outside the model loop.
