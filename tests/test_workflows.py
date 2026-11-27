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


def test_share_insight_with_gates_and_preferences(tmp_path):
    package = create_skill(tmp_path, 'echo')
    # Deliberately use platform-default newlines to cover the normalized hash path.
    (package / 'scripts' / 'run.py').write_text(BUG, encoding='utf-8')
    with Helix(HelixConfig(root=tmp_path / 'work'), oracle=demo_oracle) as engine:
        branch = engine.register(package, 'a')
        with Registry(tmp_path / 'events.sqlite') as registry:
            sequence = publish_insight(
                registry,
                'other',
                Candidate('scripts/run.py', FIX, ['observed failure']),
                BUG,
            )
            result = asyncio.run(
                adopt_insight(
                    engine,
                    registry,
                    branch.name,
                    sequence,
                    [Task('Preserve', {'text': 'WORLD'})],
                )
            )
        assert result['accepted'] and result['after'] == 1
        assert output_preference(['more_detail', 'more_detail'], opted_in=True) == 'detailed'
        assert output_preference(['more_detail', 'more_detail'], opted_in=False) == 'balanced'
        assert output_preference(['less_detail', 'less_detail'], opted_in=True) == 'concise'
        with pytest.raises(ValueError):
            output_preference(['unknown'], opted_in=True)


def test_stale_insight_is_rejected(tmp_path):
    package = create_skill(tmp_path, 'echo')
    (package / 'scripts' / 'run.py').write_text(BUG, encoding='utf-8', newline='\n')
    with Helix(HelixConfig(root=tmp_path / 'work'), oracle=demo_oracle) as engine:
        branch = engine.register(package, 'a')
        with Registry(tmp_path / 'events.sqlite') as registry:
            sequence = publish_insight(
                registry,
                'other',
                Candidate('scripts/run.py', FIX, ['observed failure']),
                BUG,
            )
            (package / 'scripts' / 'run.py').write_text('changed', encoding='utf-8')
            engine._branch(branch.name).path = str(package)
            with pytest.raises(ValueError):
                asyncio.run(
                    adopt_insight(
                        engine,
                        registry,
                        branch.name,
                        sequence,
                        [Task('Preserve', {'text': 'WORLD'})],
                    )
                )


def test_immune_precedes_oracle_in_engine(tmp_path):
    package = create_skill(tmp_path, 'echo')
    events = []
    with Registry(tmp_path / 'pathogens.sqlite') as registry:
        registry.add_pathogen('x', {'input.text': 'ABC'}, 'True', 'observed')
    engine = Helix(
        HelixConfig(
            root=tmp_path / 'work',
            immune_registry=str(tmp_path / 'pathogens.sqlite'),
        ),
        oracle=lambda path, task: events.append('oracle') or 'PASS',
    )
    try:
        engine.register(package)

        class Worker:
            def execute(self, path, inputs, timeout):
                from helix.core import execute

                return execute(path, inputs, timeout)

            def assertions(self, assertions, inputs, output):
                events.append('immune')
                return {'passed': True}

        engine.worker = Worker()
        child = asyncio.run(
            engine.evolve(
                Task('x', {'text': 'ABC'}),
                1,
                validation_tasks=[Task('x', {'text': 'def'})],
            )
        )
        assert events[0:2] == ['immune', 'oracle']
        assert len(child.history[-1]['immune']['matches']) == 1
    finally:
        engine.close()
