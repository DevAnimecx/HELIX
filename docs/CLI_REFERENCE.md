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
| `1` | A run, test, or verification gate reported failure |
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

