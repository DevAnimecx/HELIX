# CLI reference

The `helix` command is the deterministic local interface. It does not call a model, create a workspace, or run the evolution loop unless you explicitly invoke the Python API or the experimental `helix-live` command.

```bash
helix --version
helix --help
helix <command> --help
```

JSON arguments accept either an inline value or `@path/to/file.json`.

> Skill scripts, tests, and verifier assertions run on the host as your user by default. Only use code you trust. Read [SECURITY.md](../SECURITY.md) first.

## Exit codes

| Code | Meaning |
|---|---|
| `0` | Command completed successfully |
| `1` | A run, test, verification, or `--fail-on-errors` integrity gate reported failure |
| `2` | Invalid arguments, invalid JSON, invalid package, or another handled error |

`--version` and `--help` exit with code `0` through argparse.

## `helix create`

```bash
helix create NAME --root skills
```

Creates a deterministic **echo** skill scaffold in `ROOT/NAME`. The directory must not already exist. Names must start with a lowercase letter and contain only lowercase letters, digits, `_`, or `-`.

The scaffold is an example, not a task-specific solution. It creates `SKILL.md`, prompts, a script, a pytest test, meta prompts, and `.helix/` metadata.

## `helix validate`

```bash
helix validate skills/NAME
```

Parses and validates `SKILL.md` and required package files, then prints the instruction IDs as a JSON array. It checks counts, IDs, ordering, compound-behavior heuristics, optional activation conditions, and meta prompt size. It does not prove that instructions are observable or correct.

## `helix run`

```bash
helix run skills/NAME --input '{"text":"hello"}'
helix run skills/NAME --input @input.json --timeout 10
```

Validates the package, executes `scripts/run.py` in a subprocess with JSON on stdin, and prints the trace as JSON:

```json
{
  "input": {"text": "hello"},
  "output": {"result": "hello"},
  "stdout": "{\"result\": \"hello\"}\n",
  "stderr": "",
  "returncode": 0,
  "elapsed_seconds": 0.05,
  "timed_out": false
}
```

The command exits `0` only when the process returns `0` and stdout parses as JSON. `--timeout` is in seconds and defaults to `30`. Child text I/O is forced to UTF-8 so Unicode works through pipes on Windows and Unix.

## `helix test`

```bash
helix test skills/NAME
```

Validates the package and runs its `tests/` directory with the active interpreter and pytest. The default timeout is `30` seconds. Stdout and stderr are forwarded; the command returns the pytest exit code.

## `helix diagnose`

```bash
helix diagnose skills/NAME \
  --trace @trace.json \
  --observations @labels.json \
  --wrong \
  --memory .helix-memory.sqlite
```

`--trace` and `--observations` are JSON objects. Observations are keyed by instruction ID:

```json
{
  "INSTR-greeting-002": {
    "label": "NOT_FOLLOW",
    "evidence": "Input ABC produced lowercase abc"
  }
}
```

Valid labels are `FOLLOW`, `NOT_FOLLOW`, and `NOT_COVERED`. Missing instructions become `NOT_COVERED` with an explicit evidence message; this is not proof that the condition was false.

The command prints coverage labels and revision questions, and stores proposed diagnoses in the SQLite memory file. `--wrong` marks the output as incorrect, adding diagnosis questions for followed instructions. It does not patch the skill or call a model.

## `helix verify`

```bash
helix verify verifier.json --input '{"text":"a"}' --output '{"result":"a"}'
```

Loads persisted assertion expressions and evaluates them in a fresh host subprocess using `sys.executable`. Prints `passed`, `failed_assertions`, and a diagnostic. Exits `0` when all assertions pass and `1` otherwise.

Assertions are trusted Python expressions over `inputs` and `output`. An empty assertion set is inconclusive and never counts as a pass. See [SKILL_GUIDE.md](SKILL_GUIDE.md#6-use-the-assertion-verifier).

## `helix oracle`

```bash
helix oracle skills/NAME \
  --input '{"text":"hello"}' \
  --tests /absolute/path/to/private-tests \
  --image your-local-image:tag \
  --timeout 120
```

Runs a two-container Docker protocol:

1. execute the skill in a network-disabled container without the hidden tests;
2. grade the JSON output in a separate container that mounts the tests but not the skill.

Prints `PASS` or `FAIL`. Infrastructure errors raise a handled error instead of a verdict. The oracle image must already exist locally and contain Python and pytest. Oracle tests must be outside the skill tree.

Docker shares the host kernel and daemon; this protocol is defense-in-depth, not a hardened sandbox for malicious code.

## `helix route`

```bash
helix route examples/routing/hierarchy.json --task "clean csv data"
helix route examples/routing/hierarchy.json --task "clean csv data" --all
```

Loads a deterministic hierarchy and matches token triggers at each level. Without `--all`, prints the single deepest match or `null`. With `--all`, prints every matching skill route sorted deepest-first. Ambiguous deepest matches cause an error rather than an arbitrary choice.

`HelixConfig(routing_path=...)` wires the same hierarchy into `Helix.evolve`: the task instruction selects the starting active branch. The standalone command only inspects routes; it does not execute a skill.

## `helix workspace`

```bash
helix workspace status ./workspace
helix workspace status ./workspace --fail-on-errors
helix workspace recover ./workspace --apply
helix workspace recover ./workspace --apply --break-stale-lock
helix workspace unlock ./workspace --force
```

`status` prints a read-only integrity report: lock ownership and liveness, frontier validity and branch count, duplicate or orphaned branch entries, branch directory/package checks, leftover temporary files, and whether `history.git` exists. `--fail-on-errors` exits `1` when the report contains an error-severity issue, which makes the check usable in scripts; warnings such as orphaned branch directories do not fail the command.

`recover` without `--apply` only reports. With `--apply` it removes leftover temporary files and marks branches whose directories are missing as `missing`, or whose packages no longer validate as `invalid`. It refuses to run while a live lock is held and never rewrites invalid frontier JSON. `--break-stale-lock` removes a lock whose recorded process is no longer running; confirm the owner is gone first because PID reuse makes the check diagnostic.

`unlock` removes a stale lock. It refuses a live lock unless `--force` is supplied. Locking is best-effort and does not coordinate machines or network filesystems. See [state durability](ATOMIC_STATE.md).

## `helix ecosystem`

```bash
helix ecosystem stress --input '{"text":"Hi"}' --max-cases 12
helix ecosystem preference --feedback more_detail --feedback more_detail --opt-in
helix ecosystem pair --workspace ./ws --producer a --consumer b \
  --input '{"text":"hi"}' --contract @contract.json
helix ecosystem environment --workspace ./ws --branch a \
  --input '{"text":"hi"}' --base '{"threshold":5}' \
  --environments '{"production":{"threshold":50}}' \
  --name production --types '{"threshold":"integer"}'
```

- `stress` emits bounded deterministic input mutations for review. It does not execute or score them.
- `preference` returns a presentation-density suggestion from explicit feedback, only with `--opt-in`; without opt-in it returns the default.
- `pair` executes a producer and consumer in sequence and validates the producer output against a JSON contract.
- `environment` executes one branch with typed base values and named overrides. `--types` accepts `string`, `integer`, `number`, `boolean`, `object`, and `array`. The engine injects the resolved values under the reserved `_helix_context` input key.

The same workflows are available from `helix.workflows` for direct Python use.

## `helix branch`

```bash
helix branch init --repo skills
helix branch commit --repo skills --name "initial skill"
helix branch create --repo skills --name skill-NAME
helix branch list --repo skills
helix branch checkout --repo skills --name skill-NAME
```

A small Git helper rooted at `--repo` (default `.`). It commits all changes with a fixed local identity and manages ordinary Git branches. It is separate from the evolution engine's bare `history.git` snapshots and copied branch directories.

## Python entry points

| Command | Purpose |
|---|---|
| `helix` | Deterministic local CLI described above |
| `helix-demo` | Offline end-to-end demonstration in a workspace |
| `helix-live` | Experimental model-backed evolution with a Docker oracle |

### `helix-demo`

```bash
helix-demo --workspace ./helix-demo-workspace
```

Runs the deterministic case-preservation demonstration: a buggy script is registered, evaluated, evolved once, and evaluated again. The demonstration oracle is local and visible; it is not isolated. Choose a fresh workspace directory.

### `helix-live`

```bash
export HELIX_API_KEY='YOUR_KEY'
export HELIX_MODEL='YOUR_MODEL'
helix-live \
  --skill skills/greeting \
  --workspace ./helix-workspace \
  --tasks examples/live/tasks.json \
  --oracle-tests /absolute/path/to/private-tests \
  --oracle-image your-local-image:tag \
  --iterations 1 \
  --acknowledge-host-code-execution
```

Requires `HELIX_API_KEY`, `HELIX_MODEL`, and optionally `HELIX_BASE_URL` (HTTPS, except loopback). `--acknowledge-host-code-execution` is mandatory because model-written candidates and assertions can execute outside Docker. `--max-model-requests` limits calls per run. `--max-reported-tokens` stops future calls after reported usage reaches the threshold but cannot cap a single call or enforce usage the provider omits.

## Related documents

- [Skill authoring guide](SKILL_GUIDE.md)
- [Architecture](ARCHITECTURE.md)
- [Ecosystem workflows](ECOSYSTEM.md)
- [Implementation status](IMPLEMENTATION_STATUS.md)
- [State durability](ATOMIC_STATE.md)
- [Security policy](../SECURITY.md)
