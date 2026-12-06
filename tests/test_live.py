import json
from types import SimpleNamespace

import pytest
from helix.live import _load_tasks, main


def write_tasks(path, training=None, validation=None):
    payload = {
        'training': training
        if training is not None
        else {'instruction': 'train', 'inputs': {'text': 'Hello'}},
        'validation': validation
        if validation is not None
        else [{'instruction': 'validate', 'inputs': {'text': 'Hi'}}],
    }
    path.write_text(json.dumps(payload), encoding='utf-8')
    return path


def private_tests(tmp_path):
    tests = tmp_path / 'private'
    tests.mkdir()
    (tests / 'test_hidden.py').write_text('def test_hidden(): assert True\n', encoding='utf-8')
    return tests


def test_load_tasks_returns_training_and_validation(tmp_path):
    path = write_tasks(tmp_path / 'tasks.json')
    training, validation = _load_tasks(path)
    assert training.instruction == 'train'
    assert training.inputs == {'text': 'Hello'}
    assert len(validation) == 1
    assert validation[0].instruction == 'validate'


@pytest.mark.parametrize(
    'payload',
    [
        {},
        {'training': {}},
        {'training': {}, 'validation': []},
        {'training': {}, 'validation': ['not-an-object']},
        {'training': {'instruction': 'x'}, 'validation': [{'instruction': 'y', 'inputs': {}}]},
        {'training': {'instruction': '', 'inputs': {}}, 'validation': [{'instruction': 'y'}]},
    ],
)
def test_load_tasks_rejects_invalid_payloads(tmp_path, payload):
    path = tmp_path / 'tasks.json'
    path.write_text(json.dumps(payload), encoding='utf-8')
    with pytest.raises(ValueError):
        _load_tasks(path)


def test_main_requires_explicit_acknowledgement(tmp_path, capsys):
    result = main(
        [
            '--skill',
            str(tmp_path / 'echo'),
            '--workspace',
            str(tmp_path / 'work'),
            '--tasks',
            str(tmp_path / 'tasks.json'),
            '--oracle-tests',
            str(tmp_path / 'private'),
            '--oracle-image',
            'image',
        ]
    )
    assert result == 2
    assert 'acknowledge' in capsys.readouterr().err


def test_main_rejects_missing_or_empty_oracle_tests(tmp_path, capsys):
    missing = tmp_path / 'missing'
    assert (
        main(
            [
                '--skill',
                str(tmp_path / 'echo'),
                '--workspace',
                str(tmp_path / 'work'),
                '--tasks',
                str(tmp_path / 'tasks.json'),
                '--oracle-tests',
                str(missing),
                '--oracle-image',
                'image',
                '--acknowledge-host-code-execution',
            ]
        )
        == 2
    )
    assert 'test_*.py' in capsys.readouterr().err

    empty = tmp_path / 'empty'
    empty.mkdir()
    assert (
        main(
            [
                '--skill',
                str(tmp_path / 'echo'),
                '--workspace',
                str(tmp_path / 'work'),
                '--tasks',
                str(tmp_path / 'tasks.json'),
                '--oracle-tests',
                str(empty),
                '--oracle-image',
                'image',
                '--acknowledge-host-code-execution',
            ]
        )
        == 2
    )


def test_main_rejects_overlapping_oracle_tests(tmp_path, capsys):
    skill = tmp_path / 'echo'
    skill.mkdir()
    tests = skill / 'tests'
    tests.mkdir()
    (tests / 'test_hidden.py').write_text('def test_hidden(): assert True\n', encoding='utf-8')
    result = main(
        [
            '--skill',
            str(skill),
            '--workspace',
            str(tmp_path / 'work'),
            '--tasks',
            str(tmp_path / 'tasks.json'),
            '--oracle-tests',
            str(tests),
            '--oracle-image',
            'image',
            '--acknowledge-host-code-execution',
        ]
    )
    assert result == 2
    assert 'outside the skill tree' in capsys.readouterr().err


def test_main_rejects_invalid_tasks(tmp_path, capsys):
    skill = tmp_path / 'echo'
    skill.mkdir()
    tests = private_tests(tmp_path)
    tasks = tmp_path / 'tasks.json'
    tasks.write_text('{}', encoding='utf-8')
    result = main(
        [
            '--skill',
            str(skill),
            '--workspace',
            str(tmp_path / 'work'),
            '--tasks',
            str(tasks),
            '--oracle-tests',
            str(tests),
            '--oracle-image',
            'image',
            '--acknowledge-host-code-execution',
        ]
    )
    assert result == 2
    assert 'training and validation' in capsys.readouterr().err


@pytest.mark.parametrize(
    'bad_task',
    [
        {'instruction': 'x', 'inputs': []},
        {'instruction': 'x', 'inputs': {}, 'oracle_test': 1},
        {'instruction': 'x', 'inputs': {}, 'timeout': 0},
        {'instruction': 'x', 'inputs': {}, 'timeout': True},
        {'instruction': 'x', 'inputs': {}, 'tags': 'tag'},
    ],
)
def test_load_tasks_validates_task_fields(tmp_path, bad_task):
    path = tmp_path / 'tasks.json'
    path.write_text(
        json.dumps({'training': bad_task, 'validation': [{'instruction': 'y', 'inputs': {}}]}),
        encoding='utf-8',
    )
    with pytest.raises(ValueError):
        _load_tasks(path)


def test_load_tasks_rejects_non_object_training(tmp_path):
    path = tmp_path / 'tasks.json'
    path.write_text(
        json.dumps({'training': [], 'validation': [{'instruction': 'y', 'inputs': {}}]}),
        encoding='utf-8',
    )
    with pytest.raises(ValueError):
        _load_tasks(path)


def test_main_rejects_invalid_json(tmp_path, capsys):
    skill = tmp_path / 'echo'
    skill.mkdir()
    tests = private_tests(tmp_path)
    tasks = tmp_path / 'tasks.json'
    tasks.write_text('{', encoding='utf-8')
    result = main(
        [
            '--skill',
            str(skill),
            '--workspace',
            str(tmp_path / 'work'),
            '--tasks',
            str(tasks),
            '--oracle-tests',
            str(tests),
            '--oracle-image',
            'image',
            '--acknowledge-host-code-execution',
        ]
    )
    assert result == 2
    assert 'helix-live:' in capsys.readouterr().err


def test_main_runs_evolution_and_reports_usage(monkeypatch, tmp_path, capsys):
    skill = tmp_path / 'echo'
    skill.mkdir()
    tests = private_tests(tmp_path)
    tasks = write_tasks(tmp_path / 'tasks.json')
    calls = {}
    monkeypatch.setattr('helix.live.oracle', lambda *args, **kwargs: 'PASS')

    class FakeAdapter:
        def __init__(self, **kwargs):
            assert kwargs['max_requests'] == 7
            assert kwargs['max_reported_tokens'] == 900
            self.requests = 2
            self.prompt_tokens = 12
            self.completion_tokens = 5
            self.unreported_usage = 0

    class FakeEngine:
        def __init__(self, config, adapter, oracle_callback):
            assert config.root == tmp_path / 'work'
            assert callable(oracle_callback)
            self.branches = {}
            self.adapter = adapter
            self.oracle_callback = oracle_callback

        def register(self, path, name):
            calls['register'] = (path, name)
            return SimpleNamespace(name=name, path=str(path))

        async def evolve(self, training, iterations, *, branch_name, validation_tasks):
            calls['oracle'] = self.oracle_callback(skill, training)
            calls['evolve'] = (training, iterations, branch_name, validation_tasks)
            return SimpleNamespace(
                name=branch_name,
                path=str(skill),
                validation=1.0,
                generation=1,
            )

        def close(self):
            calls['closed'] = True

    monkeypatch.setattr('helix.live.Helix', FakeEngine)
    monkeypatch.setattr('helix.live.FiveAgentAdapter', FakeAdapter)
    result = main(
        [
            '--skill',
            str(skill),
            '--workspace',
            str(tmp_path / 'work'),
            '--tasks',
            str(tasks),
            '--oracle-tests',
            str(tests),
            '--oracle-image',
            'image',
            '--iterations',
            '2',
            '--max-model-requests',
            '7',
            '--max-reported-tokens',
            '900',
            '--acknowledge-host-code-execution',
        ]
    )
    assert result == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload['branch'] == 'echo-root'
    assert payload['validation'] == 1.0
    assert payload['model_usage'] == {
        'requests': 2,
        'prompt_tokens': 12,
        'completion_tokens': 5,
        'unreported_calls': 0,
    }
    assert calls['register'][1] == 'echo-root'
    assert calls['oracle'] == 'PASS'
    assert calls['evolve'][1] == 2
    assert calls['evolve'][2] == 'echo-root'
    assert len(calls['evolve'][3]) == 1
    assert calls['closed'] is True


def test_main_reports_evolution_errors_and_closes_engine(monkeypatch, tmp_path, capsys):
    skill = tmp_path / 'echo'
    skill.mkdir()
    tests = private_tests(tmp_path)
    tasks = write_tasks(tmp_path / 'tasks.json')
    closed = []

    class FakeAdapter:
        def __init__(self, **kwargs):
            self.requests = 0
            self.prompt_tokens = 0
            self.completion_tokens = 0
            self.unreported_usage = 0

    class FakeEngine:
        def __init__(self, *args, **kwargs):
            self.branches = {}

        def register(self, path, name):
            return SimpleNamespace(name=name, path=str(path))

        async def evolve(self, *args, **kwargs):
            raise RuntimeError('model unavailable')

        def close(self):
            closed.append(True)

    monkeypatch.setattr('helix.live.Helix', FakeEngine)
    monkeypatch.setattr('helix.live.FiveAgentAdapter', FakeAdapter)
    result = main(
        [
            '--skill',
            str(skill),
            '--workspace',
            str(tmp_path / 'work'),
            '--tasks',
            str(tasks),
            '--oracle-tests',
            str(tests),
            '--oracle-image',
            'image',
            '--acknowledge-host-code-execution',
        ]
    )
    assert result == 2
    assert 'model unavailable' in capsys.readouterr().err
    assert closed == [True]
