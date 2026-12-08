import asyncio
import json
from pathlib import Path

import pytest
from helix.core import create_skill, parse_skill
from helix.demo import run_demo
from helix.evolution import Candidate, Helix, HelixConfig, StrategyStore, Task


def test_end_to_end_demo(tmp_path):
    result = asyncio.run(run_demo(tmp_path / 'demo'))
    assert result['before_pass_rate'] == 0
    assert result['after_pass_rate'] == 1
    assert len(result['lineage']) == 2
    assert result['training_oracle'] == 'FAIL'
    with Helix(HelixConfig(root=tmp_path / 'demo')) as engine:
        assert result['best_branch'] in engine.branches


def test_candidate_gate_and_empty_evidence(tmp_path):
    package = create_skill(tmp_path, 'sample')
    with Helix(HelixConfig(root=tmp_path / 'state')) as engine:
        ids = {instruction.id for instruction in parse_skill(package / 'SKILL.md')}
        with pytest.raises(ValueError):
            engine._apply(package, Candidate('scripts/run.py', 'broken', []), ids)
        with pytest.raises(ValueError):
            engine._apply(package, Candidate('../escape', 'x', ['trace']), ids)
        with pytest.raises(ValueError):
            engine._apply(
                package,
                Candidate('scripts/run.py', 'raise RuntimeError()', ['trace']),
                ids,
            )


def test_requires_oracle_and_validation(tmp_path):
    package = create_skill(tmp_path, 'sample')
    with Helix(HelixConfig(root=tmp_path / 'state')) as engine:
        branch = engine.register(package)
        with pytest.raises(ValueError):
            asyncio.run(engine.evolve(Task('x', {}), branch_name=branch.name))
        with pytest.raises(RuntimeError):
            asyncio.run(engine.evaluate(branch.name, [Task('x', {})]))


def test_strategy_persistence_and_archival(tmp_path):
    path = tmp_path / 'strat.db'
    with StrategyStore(path) as store:
        for _ in range(3):
            store.record('missing', 'demo', False, 'failed')
        result = store.search('missing')[0]
        assert not result['active'] and result['confidence'] < 0.3

    with StrategyStore(path) as store:
        assert len(store.search()) == 1


def test_merge_and_prune(tmp_path):
    package = create_skill(tmp_path, 'sample')
    with Helix(HelixConfig(root=tmp_path / 'state')) as engine:
        engine.register(package, 'a')
        branch_b = engine.register(package, 'b')
        (Path(branch_b.path) / 'tests' / 'test_extra.py').write_text(
            'def test_true(): assert True\n', encoding='utf-8'
        )
        child = asyncio.run(engine.merge('a', 'b'))
        assert (Path(child.path) / 'tests' / 'test_extra.py').exists()
        assert engine.branches['a'].status == 'merged'
        asyncio.run(engine.prune(child.name))
        assert engine.branches[child.name].status == 'pruned'


def test_fork_and_plateau(tmp_path):
    package = create_skill(tmp_path, 'sample')
    with Helix(HelixConfig(root=tmp_path / 'state', H=2)) as engine:
        root = engine.register(package)
        root.history = [{'baseline_validation': 0.5, 'best_validation': 0.5}] * 2
        child = asyncio.run(engine.fork(root.name))
        assert child.parent_branch == root.name
        assert len(asyncio.run(engine.get_lineage(child.name))) == 2
        pruned = asyncio.run(engine.prune_plateaued(protect=child.name))
        assert root.name in pruned
        assert engine.branches[root.name].status == 'plateaued'
        assert child.status == 'active'


def test_equal_training_validation_rejected(tmp_path):
    package = create_skill(tmp_path, 'sample')
    with Helix(HelixConfig(root=tmp_path / 'state')) as engine:
        branch = engine.register(package)
        with pytest.raises(ValueError):
            asyncio.run(
                engine.evolve(
                    Task('same', {'text': 'x'}),
                    branch_name=branch.name,
                    validation_tasks=[Task('same', {'text': 'x'})],
                )
            )


def test_git_backed_lineage(tmp_path):
    package = create_skill(tmp_path, 'sample')
    with Helix(HelixConfig(root=tmp_path / 'state')) as engine:
        root = engine.register(package)
        child = asyncio.run(engine.fork(root.name))
        assert engine.git is not None
        assert engine.git.commit(root.name) in engine.git.parents(child.name)
        assert 'INSTR-sample-001' in engine.git.show(child.name, 'SKILL.md')


def test_config_validation(tmp_path):
    with pytest.raises(ValueError):
        HelixConfig(root=tmp_path, frontier_size=0)
    with pytest.raises(ValueError):
        HelixConfig(root=tmp_path, weights=(1, -1, 0))
    with pytest.raises(ValueError):
        HelixConfig(root=tmp_path, weights=(0, 0, 0))
    with pytest.raises(ValueError):
        HelixConfig(root=tmp_path, worker_image='   ')


def test_invalid_frontier_state_is_rejected_without_opening_store(tmp_path):
    root = tmp_path / 'state'
    root.mkdir()
    (root / 'frontier.json').write_text('{}', encoding='utf-8')
    with pytest.raises(ValueError):
        Helix(HelixConfig(root=root))
    assert not (root / 'strategies.sqlite').exists()


def test_frontier_rejects_duplicate_names_and_escaping_paths(tmp_path):
    package = create_skill(tmp_path, 'sample')
    root = tmp_path / 'state'
    with Helix(HelixConfig(root=root)) as engine:
        engine.register(package, 'valid-name')
    statefile = root / 'frontier.json'
    original = json.loads(statefile.read_text(encoding='utf-8'))

    statefile.write_text(json.dumps([*original, original[0]]), encoding='utf-8')
    with pytest.raises(ValueError, match='duplicate branch name'):
        Helix(HelixConfig(root=root))

    escaped = dict(original[0], name='escaped', path=str(package))
    statefile.write_text(json.dumps([escaped]), encoding='utf-8')
    with pytest.raises(ValueError, match='outside the workspace'):
        Helix(HelixConfig(root=root))


def test_frontier_rejects_invalid_entry_fields(tmp_path):
    package = create_skill(tmp_path, 'sample')
    root = tmp_path / 'state'
    with Helix(HelixConfig(root=root)) as engine:
        engine.register(package, 'valid-name')
    statefile = root / 'frontier.json'
    original = json.loads(statefile.read_text(encoding='utf-8'))

    mutations = [
        ({'score': float('nan')}, 'invalid score'),
        ({'generation': -1}, 'invalid generation'),
        ({'history': ['not-an-object']}, 'invalid history'),
        ({'unexpected': True}, 'invalid fields'),
    ]
    for changes, message in mutations:
        statefile.write_text(
            json.dumps([dict(original[0], **changes)]),
            encoding='utf-8',
        )
        with pytest.raises(ValueError, match=message):
            Helix(HelixConfig(root=root))


def test_register_rejects_duplicate_and_bad_names(tmp_path):
    package = create_skill(tmp_path, 'sample')
    with Helix(HelixConfig(root=tmp_path / 'state')) as engine:
        engine.register(package, 'valid-name')
        with pytest.raises(ValueError):
            engine.register(package, 'valid-name')
        with pytest.raises(ValueError):
            engine.register(package, 'bad name')


def test_safe_target_boundaries(tmp_path):
    with pytest.raises(ValueError):
        Helix._safe_target(tmp_path, '../escape')
    with pytest.raises(ValueError):
        Helix._safe_target(tmp_path, 'tests/test_basic.py')
    assert Helix._safe_target(tmp_path, 'SKILL.md') == (tmp_path / 'SKILL.md').resolve()
    assert (
        Helix._safe_target(tmp_path, 'scripts/run.py')
        == (tmp_path / 'scripts' / 'run.py').resolve()
    )
