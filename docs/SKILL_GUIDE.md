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

