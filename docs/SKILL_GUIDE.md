# Building a skill with HELIX

This guide covers the **current implementation**, not the full autonomous-HELIX roadmap. You will create a skill, define its instruction blocks, implement its execution contract, test it, inspect a trace, and explore diagnostics.

> Skill scripts, tests, and verifier assertions run on your host. Work only with trusted code in a disposable, non-sensitive environment.

## 1. Install and scaffold

From the repository root:

```bash
python -m pip install -e '.[dev]'
helix create greeting --root skills
```

The `greeting` directory must not already exist. Skill names must begin with a lowercase letter and use lowercase letters, numbers, `_`, or `-`. The command creates a working **echo** skill with five example instructions, a Python script, a pytest test, prompts, meta files, and metadata. It does not infer a task-specific skill from the name.

```text
skills/greeting/
├── SKILL.md
├── prompts/{system.md,context.md}
├── scripts/run.py
├── tests/test_basic.py
├── coverage/
├── meta/{analyzer,retriever,allocator,proposer,evolver}.md
└── .helix/{history,lineage,score}.json
```

## 2. Write EARS-style instructions

Edit `skills/greeting/SKILL.md`. The current parser accepts blank-line-separated instruction blocks, each with a stable ID, activation line and behavior line, followed by optional constraints and output:

```text
INSTR-greeting-001
WHEN the input contains a text value
THE SKILL SHALL return the input text
CONSTRAINT: preserve the input text exactly
OUTPUT: a JSON object containing the result
```

Rules enforced by the current validator:

- Use **5–25** instructions with unique IDs of the form `INSTR-<lowercase-name>-<at-least-three-digits>`.
- Start each block with the ID, then `WHEN ...`, then `THE SKILL SHALL ...`.
- Separate blocks with a blank line; lines beginning with `#` are ignored.
- Add up to three `CONSTRAINT: ...` lines, followed by at most one `OUTPUT: ...` line.
- Behaviors containing the word `and` are rejected by a conservative heuristic. This may reject a genuinely atomic statement.
- Keep all five `meta/*.md` files; each is limited to 1,500 characters as an approximate size guard, **not** a model-token limit.

The parser checks syntax. It **cannot prove** that a condition is machine-checkable, behavior is atomic, constraints are meaningful, or an instruction has been followed. Choose observable activation conditions and measurable outcomes yourself. Keep IDs stable when revising instructions. The Python `validate_package(path, previous_ids)` function can check an explicit baseline; the standalone CLI does not compare against a previous revision.

Validate:

```bash
helix validate skills/greeting
```

### Optional machine-readable activation conditions

For conditions expressible in a small declarative language, create `skills/greeting/.helix/conditions.json`:

```json
{
  "INSTR-greeting-001": {"path": "input.text", "op": "exists"},
  "INSTR-greeting-002": {"path": "input.limit", "op": "gte", "value": 10}
}
```

Supported operators are `exists`, `eq`, `ne`, `gt`, `gte`, `lt`, `lte`, and `in`, plus nested `all`/`any` groups. Missing values produce an unknown result except for `exists`. During `Helix.evolve`, a condition that evaluates false overrides the corresponding coverage label to `NOT_COVERED`. A true condition does **not** prove the behavior was followed; a missing condition remains unknown. The framework cannot prove that this schema faithfully reflects the natural-language `WHEN` line. The ordinary `helix diagnose` command does not currently apply these conditions.

## 3. Implement the skill

`scripts/run.py` is the execution entry point. It receives a JSON value on standard input and must write one JSON value to standard output. Log diagnostic information to standard error, not standard output. A minimal deterministic implementation:

```python
import json
import sys

data = json.load(sys.stdin)
text = data.get("text", "")
if not isinstance(text, str):
    raise ValueError("text must be a string")
print(json.dumps({"result": text}, ensure_ascii=False))
```

Save this as `skills/greeting/scripts/run.py`. Make dependencies explicit in your own deployment; the scaffold and execution runner do not install them. Do not call a model from deterministic scripts if repeatability is required. The framework does not prove determinism.

Run it:

```bash
helix run skills/greeting --input '{"text":"Hello HELIX"}'
```

The output is an execution trace containing `input`, `output`, `stdout`, `stderr`, `returncode`, `elapsed_seconds`, and `timed_out`. Successful script output should appear as:

```json
{"result": "Hello HELIX"}
```

A nonzero return code, timeout, or non-JSON output signals failure. Avoid putting secrets in inputs: traces may be saved in evolution history or sent to a configured model provider.

## 4. Write tests

Add pytest files in `skills/greeting/tests/`. For example, create `test_roundtrip.py`:

```python
import json
import subprocess
import sys
from pathlib import Path

SCRIPT = Path(__file__).parents[1] / "scripts" / "run.py"


def run_skill(text):
    proc = subprocess.run(
        [sys.executable, str(SCRIPT)],
        input=json.dumps({"text": text}),
        text=True,
        capture_output=True,
        check=True,
    )
    return json.loads(proc.stdout)


def test_preserves_unicode_and_case():
    assert run_skill("Hello 世界") == {"result": "Hello 世界"}


def test_preserves_empty_text():
    assert run_skill("") == {"result": ""}
```

Run the per-skill gate:

```bash
helix test skills/greeting
```

The gate runs pytest with a 30-second timeout by default. A passing suite is necessary for staged evolution candidates, but not proof of correctness. Test meaningful failure modes, boundaries, and expected errors. Test code executes on the host.

## 5. Diagnose a run

The CLI accepts a trace and **explicit observations** keyed by instruction ID. The current judge does not automatically analyze a trace unless you provide an adapter. For example:

```bash
helix diagnose skills/greeting \
  --trace '{"input":{"text":"ABC"},"output":{"result":"abc"}}' \
  --observations '{"INSTR-greeting-002":{"label":"NOT_FOLLOW","evidence":"Input ABC produced lowercase abc"}}' \
  --wrong --memory ./memory.sqlite
```

The command returns coverage labels and revision questions, and persists proposed diagnoses to SQLite. Unobserved instructions become `NOT_COVERED` with an explanation that activation evidence is unavailable; this is not proof the condition was false. Review labels yourself. The CLI does not apply a patch or automatically evaluate and roll it back.

Coverage labels are `FOLLOW`, `NOT_FOLLOW`, and `NOT_COVERED`. The coverage adapter's interface does not accept an oracle verdict. This API separation is not a hardened process or data-isolation boundary.

