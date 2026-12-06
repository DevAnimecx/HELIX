import asyncio
import json
from pathlib import Path

import pytest
from helix.core import create_skill
from helix.evolution import Helix, HelixConfig, Task

CONTEXT_SCRIPT = (
    'import json, sys\n'
    'data = json.load(sys.stdin)\n'
    'print(json.dumps({"result": data.get("text", ""), '
    '"context": data.get("_helix_context")}, ensure_ascii=False))\n'
)


def _context_skill(tmp_path: Path) -> Path:
    package = create_skill(tmp_path, 'echo')
    (package / 'scripts' / 'run.py').write_text(CONTEXT_SCRIPT, encoding='utf-8', newline='\n')
    return package


def test_environment_context_is_injected_into_execution_and_oracle(tmp_path):
    package = _context_skill(tmp_path)
    seen = []

    def oracle(path, task):
        seen.append(task.inputs)
        return 'PASS'

    with Helix(
        HelixConfig(
            root=tmp_path / 'workspace',
            environment_name='production',
            environment_base={'threshold': 5},
            environment_overrides={'production': {'threshold': 50}},
            environment_types={'threshold': int},
        ),
        oracle=oracle,
    ) as engine:
        branch = engine.register(package)
        trace = engine._execute(Path(branch.path), {'text': 'Hi'}, 10)
        assert trace['output']['context'] == {
            'environment': 'production',
            'parameters': {'threshold': 50},
        }
        asyncio.run(engine.evaluate(branch.name, [Task('check', {'text': 'Hi'})]))

    assert seen[0]['_helix_context']['parameters']['threshold'] == 50
    assert seen[0]['text'] == 'Hi'


def test_environment_rejects_reserved_context_and_invalid_config(tmp_path):
    package = _context_skill(tmp_path)
    with Helix(
        HelixConfig(
            root=tmp_path / 'workspace',
            environment_name='production',
            environment_types={'threshold': int},
        )
    ) as engine:
        engine.register(package)
        with pytest.raises(ValueError):
            engine._environment_payload({'_helix_context': {}})
        assert engine._environment_payload({'text': 'x'})['_helix_context'] == {
            'environment': 'production',
            'parameters': {},
        }

    with pytest.raises(ValueError):
        HelixConfig(root=tmp_path / 'x', environment_name='production')
    with pytest.raises(ValueError):
        HelixConfig(root=tmp_path / 'x', environment_types={'threshold': int})
    with (
        Helix(
            HelixConfig(
                root=tmp_path / 'invalid-value',
                environment_name='production',
                environment_types={'threshold': int},
                environment_overrides={'production': {'threshold': 'wrong'}},
            )
        ) as engine,
        pytest.raises(ValueError),
    ):
        engine._environment_payload({'text': 'x'})


def test_routing_selects_branch_for_evolution(tmp_path):
    package = _context_skill(tmp_path)
    routing = tmp_path / 'routes.json'
    routing.write_text(
        json.dumps(
            [
                {
                    'name': 'data',
                    'triggers': ['data'],
                    'children': [{'name': 'csv', 'triggers': ['csv'], 'skill': 'clean-csv'}],
                }
            ]
        ),
        encoding='utf-8',
    )
    with Helix(
        HelixConfig(root=tmp_path / 'workspace', routing_path=routing),
        oracle=lambda path, task: 'PASS',
    ) as engine:
        branch = engine.register(package, 'clean-csv')
        route = engine.select_route('clean csv data')
        assert route is not None and route['skill'] == 'clean-csv'
        result = asyncio.run(
            engine.evolve(
                Task('clean csv data', {'text': 'Hi'}),
                1,
                validation_tasks=[Task('other', {'text': 'X'})],
            )
        )
        assert result.name == branch.name
        with pytest.raises(ValueError):
            engine.branch_for_task('unmatched task')


def test_routing_rejects_ambiguous_and_missing_skills(tmp_path):
    package = _context_skill(tmp_path)
    routing = tmp_path / 'routes.json'
    routing.write_text(
        json.dumps([{'name': 'echo', 'triggers': ['echo'], 'skill': 'echo'}]),
        encoding='utf-8',
    )
    with Helix(HelixConfig(root=tmp_path / 'workspace', routing_path=routing)) as engine:
        engine.register(package, 'a')
        engine.register(package, 'b')
        with pytest.raises(ValueError, match='Ambiguous'):
            engine.branch_for_task('echo this')
    with (
        Helix(HelixConfig(root=tmp_path / 'workspace-2', routing_path=routing)) as engine,
        pytest.raises(ValueError, match='No active branch'),
    ):
        engine.branch_for_task('echo this')


def test_routing_file_must_exist(tmp_path):
    with pytest.raises(ValueError, match='Routing hierarchy not found'):
        Helix(HelixConfig(root=tmp_path / 'workspace', routing_path=tmp_path / 'missing.json'))


def test_routing_requires_configuration(tmp_path):
    with Helix(HelixConfig(root=tmp_path / 'workspace')) as engine:
        assert engine.select_route('anything') is None
        with pytest.raises(ValueError, match='No routing hierarchy configured'):
            engine.branch_for_task('anything')


def test_failed_constructor_does_not_leave_lock(tmp_path):
    with pytest.raises(ValueError):
        Helix(HelixConfig(root=tmp_path / 'workspace', routing_path=tmp_path / 'missing.json'))
    with Helix(HelixConfig(root=tmp_path / 'workspace')):
        pass
