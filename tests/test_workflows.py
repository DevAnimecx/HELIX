import asyncio

import pytest
from helix.core import create_skill
from helix.demo import BUG, FIX, DemoAdapter, demo_oracle
from helix.ecosystem import Registry
from helix.evolution import Candidate, Helix, HelixConfig, Task
from helix.workflows import (
    adopt_insight,
    adversarial_inputs,
    crossover,
    dream,
    immune_check,
    output_preference,
    publish_insight,
    run_in_environment,
    run_pair,
    wake,
)


def test_pair_contract_and_context(tmp_path):
    package = create_skill(tmp_path, 'echo')
    with Helix(HelixConfig(root=tmp_path / 'work')) as engine:
        a = engine.register(package, 'a')
        b = engine.register(package, 'b')
        bad = run_pair(
            engine,
            a.name,
            b.name,
            {'text': 'hi'},
            {'type': 'object', 'required': ['other']},
        )
        assert not bad['passed'] and bad['stage'] == 'contract'
        trace = run_in_environment(
            engine,
            a.name,
            {'text': 'Hi'},
            {'threshold': 5},
            {'production': {'threshold': 50}},
            'production',
            {'threshold': int},
        )
        assert trace['input']['_helix_context']['parameters']['threshold'] == 50


def test_crossover_rejects_without_improvement(tmp_path):
    package = create_skill(tmp_path, 'echo')
    with Helix(HelixConfig(root=tmp_path / 'work'), oracle=lambda path, task: 'PASS') as engine:
        a = engine.register(package, 'a')
        b = engine.register(package, 'b')
        result = asyncio.run(crossover(engine, a.name, b.name, set(), [Task('x', {})]))
        assert not result['accepted'] and result['scores'] == [1, 1, 1]


def test_immune_requires_worker_and_stress(tmp_path):
    create_skill(tmp_path, 'echo')
    with Helix(HelixConfig(root=tmp_path / 'work')) as engine:
        with Registry(tmp_path / 'pathogens.sqlite') as registry:
            registry.add_pathogen('null', {'input.x': None}, 'output is not None', 'trace')
            with pytest.raises(RuntimeError):
                immune_check(engine, registry, Task('x', {'x': None}), {})
        assert adversarial_inputs({'text': 'hello'}, 2) == [{'text': ''}, {'text': 'HELLO'}]
        with pytest.raises(ValueError):
            adversarial_inputs({'text': 'hello'}, 0)


def test_dream_stages_then_wakes(tmp_path):
    package = create_skill(tmp_path, 'echo')
    (package / 'scripts' / 'run.py').write_text(BUG, encoding='utf-8', newline='\n')
    with Helix(HelixConfig(root=tmp_path / 'work'), DemoAdapter(), demo_oracle) as engine:
        branch = engine.register(package)
        trained = Task('Preserve', {'text': 'MiX'})
        held_out = [Task('Preserve', {'text': 'WORLD'})]
        names = asyncio.run(dream(engine, branch.name, [trained], held_out))
        assert len(names) == 1 and engine.branches[names[0]].status == 'staged'
        assert wake(engine, names[0]).status == 'active'
