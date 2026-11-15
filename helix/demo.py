"""Deterministic, offline end-to-end demonstration; not a general AI agent."""

from __future__ import annotations

import asyncio
import json
import tempfile
from pathlib import Path

from .core import create_skill, execute
from .evolution import Candidate, Helix, HelixConfig, NullAdapter, Task

FIX = (
    'import json, sys\n'
    'data = json.load(sys.stdin)\n'
    'print(json.dumps({"result": data.get("text", "")}, ensure_ascii=False))\n'
)
BUG = (
    'import json, sys\n'
    'data = json.load(sys.stdin)\n'
    'text = data.get("text", "")\n'
    'print(json.dumps({"result": text if text == "Hello" else text.lower()}, '
    'ensure_ascii=False))\n'
)


class DemoAdapter(NullAdapter):
    """Small deterministic adapter that recognizes the demo's case bug."""

    def observations(self, instructions, task, trace):
        item = next(instruction for instruction in instructions if instruction.id.endswith('-002'))
        if any(character.isupper() for character in task.inputs.get('text', '')):
            followed = trace.get('output', {}).get('result') == task.inputs['text']
            return {
                item.id: {
                    'label': 'FOLLOW' if followed else 'NOT_FOLLOW',
                    'evidence': (
                        f'Input {task.inputs["text"]!r}; observed output {trace.get("output")!r}'
                    ),
                }
            }
        return {}

    def candidates(self, task, trace, labels, diagnostics, package, k):
        evidence = [item['evidence'] for item in diagnostics if item['label'] == 'NOT_FOLLOW']
        return (
            [Candidate('scripts/run.py', FIX, evidence, 'Preserve input case')] if evidence else []
        )


def demo_oracle(path: Path, task: Task) -> str:
    """A local, visible oracle used only by the demonstration."""

    trace = execute(path, task.inputs)
    return 'PASS' if trace['output'] == {'result': task.inputs['text']} else 'FAIL'


async def run_demo(root: Path) -> dict:
    """Run the deterministic integration demonstration in a fresh workspace."""

    root.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory() as temp:
        skill = create_skill(Path(temp), 'echo')
        (skill / 'scripts' / 'run.py').write_text(BUG, encoding='utf-8', newline='\n')
        engine = Helix(HelixConfig(root=root, H=2), DemoAdapter(), demo_oracle)
        name = 'echo-root'
        try:
            if name in engine.branches:
                raise ValueError('Demo workspace is not empty; choose a new directory')
            engine.register(skill, name)
            training = Task('Preserve text', {'text': 'HeLLo'})
            held_out = [
                Task('Preserve text', {'text': 'HELIX'}),
                Task('Preserve text', {'text': 'World'}),
            ]
            before = await engine.evaluate(name, held_out)
            best = await engine.evolve(training, 1, branch_name=name, validation_tasks=held_out)
            after = await engine.evaluate(best.name, held_out)
            lineage = await engine.get_lineage(best.name)
            return {
                'before_pass_rate': before.pass_rate,
                'after_pass_rate': after.pass_rate,
                'best_branch': best.name,
                'lineage': [branch.name for branch in lineage],
                'training_oracle': best.history[-1]['oracle'],
                'candidate_results': best.history[-1]['candidates'],
                'note': 'Demonstration oracle is local, visible, and not isolated.',
            }
        finally:
            engine.close()


def main() -> None:
    import argparse

    parser = argparse.ArgumentParser(description='Run the deterministic HELIX demo.')
    parser.add_argument('--workspace', default='helix-demo-workspace')
    args = parser.parse_args()
    print(json.dumps(asyncio.run(run_demo(Path(args.workspace))), indent=2))


if __name__ == '__main__':  # pragma: no cover
    main()
