# Ecosystem workflows

These are explicit, local Python workflows. They do not establish isolation, schedule themselves, or prove that improvements generalize. Unless a worker is configured, skill code runs on the host. The optional Docker worker is not a hardened security boundary. Use trusted workloads only and read [SECURITY.md](../SECURITY.md).

```python
from helix.workflows import (
    crossover,
    immune_check,
    dream,
    wake,
    run_pair,
    run_in_environment,
    adversarial_inputs,
    publish_insight,
    adopt_insight,
    output_preference,
)
```

## Crossover

`await crossover(engine, branch_a, branch_b, take_b, validation_tasks)` combines selected instruction IDs from parent B with parent A, preserves the union of IDs, unions non-conflicting test files, runs the test gate, and evaluates the result against both parents. It creates a child only if the candidate strictly beats both parent scores. Scripts are inherited from A; the caller chooses the instructions. This is not autonomous genetic search, and the reused validation set is not an independent final benchmark.

## Pathogen checks

`Registry.add_pathogen(tag, conditions, test_expression, evidence)` stores a signature and Python assertion expression. `immune_check(engine, registry, task, output)` runs matching assertions through the configured worker and refuses to execute them without a worker. To check before each training oracle call, set `HelixConfig(immune_registry='/path/to/registry.sqlite', worker_image='your-image')`. Matching uses exact values, not semantic pattern discovery; the check is informational and does not automatically repair or block a candidate. Registry contents and assertions must still be trusted. Linux CI exercises the Docker worker protocol with a disposable image, but it remains defense-in-depth rather than a hardened sandbox.

## Offline staging (dream / wake)

`await dream(engine, branch_name, tasks, validation_tasks, max_tasks=3)` sequentially evolves on caller-provided tasks and marks improved descendants `staged`. `wake(engine, staged_branch)` explicitly activates one. There is no built-in cron scheduler, automatic replay extraction, parallel batching, durable job queue, or guaranteed zero-latency repair. Evolution can affect existing frontier state while staging; it is not a fully isolated transaction.

## Paired execution and environment context

`run_pair(engine, producer, consumer, input, contract)` runs the producer, validates its output against a small JSON-like contract, and only then runs the consumer. It checks interface compatibility but does not co-evolve or automatically adapt either skill.

`run_in_environment(engine, branch, inputs, base, environments, name, allowed)` injects typed parameters under `_helix_context` in the JSON input. The skill must explicitly read those parameters. For the evolution loop, `HelixConfig(environment_name=..., environment_base=..., environment_overrides=..., environment_types=...)` injects the same context into branch execution and oracle tasks. It does not change an EARS instruction or search for environment settings automatically.

## Adversarial input suggestions

`adversarial_inputs(inputs, max_cases=12)` produces bounded deterministic mutations of strings, numbers and lists. It supplies **no expected answers**, coverage targeting, or automatic execution; users must define a legitimate oracle and run the resulting tasks through the usual gates. Generated inputs may be invalid for a task.

## Sharing candidate insights

`publish_insight(registry, source_branch, candidate, base_content)` stores a candidate event and a hash of the expected base file. `await adopt_insight(engine, registry, target_branch, event_seq, validation_tasks)` rejects a mismatched base, runs deterministic validation and skill tests, and requires validation improvement before making a new child. Evidence strings are not independently authenticated. Adoption is explicit, not a real-time subscription; registry contents can contain sensitive code and should be protected.

## Ancestor exploration and presentation preferences

`await engine.fork(name)` creates a tested child of a retained ancestor, leaving exploration and comparison to the caller. `output_preference(feedback, opted_in=True)` returns a presentation-density suggestion from explicit recent feedback; it infers no user expertise, stores nothing, and does not automatically alter output. Consent and deletion of any stored feedback are the caller's responsibility.
