import json

import pytest
from helix.core import create_skill
from helix.evolution import Task
from helix.meta_pipeline import FiveAgentAdapter


def test_five_role_sequence_and_bounded_allocation(monkeypatch, tmp_path):
    adapter = FiveAgentAdapter('key', 'http://localhost:1234/v1', 'model')
    seen = []

    def call(role, data):
        seen.append((role, data))
        if role.startswith('Allocator'):
            return {'budget': 99}
        if role.startswith('Proposer'):
            return {
                'candidates': [
                    {
                        'target_file': 'scripts/run.py',
                        'content': 'print(1)',
                        'evidence_refs': ['evidence'],
                    }
                ]
            }
        return {'ok': True}

    monkeypatch.setattr(adapter, '_call', call)
    package = create_skill(tmp_path, 'demo')
    result = adapter.candidates(
        Task('test', {}, oracle_test='/secret'),
        {},
        {'a': {'evidence': 'evidence'}},
        [],
        package,
        2,
    )
    assert len(seen) == 5
    assert adapter.last_pipeline['allocation'] == 2
    assert len(result) == 1
    assert '/secret' not in json.dumps(seen)
    assert [item[0].split(':')[0] for item in seen] == [
        'Analyzer',
        'Retriever',
        'Allocator',
        'Proposer',
        'Evolver',
    ]


def test_prepare_iteration_filters_sensitive_context(monkeypatch, tmp_path):
    adapter = FiveAgentAdapter('key', 'http://localhost:1234/v1', 'model')
    history = [
        {
            'iteration': 1,
            'diagnoses': ['safe'],
            'candidates': [],
            'baseline_validation': 0.1,
            'best_validation': 0.2,
            'trace': 'SENSITIVE TRACE',
            'coverage': 'SENSITIVE COVERAGE',
        }
    ]
    adapter.prepare_iteration(history, [{'pattern': 'p', 'confidence': 0.9, 'active': 1}])
    assert adapter.recent[0]['iteration'] == 1
    assert 'trace' not in adapter.recent[0]
    assert 'coverage' not in adapter.recent[0]
    assert adapter.strategies == [{'pattern': 'p', 'confidence': 0.9}]


def test_request_budget_and_usage(monkeypatch, tmp_path):
    import io

    class Response:
        def __enter__(self):
            return io.BytesIO(
                json.dumps(
                    {
                        'usage': {'prompt_tokens': 3, 'completion_tokens': 2},
                        'choices': [{'message': {'content': '{}'}}],
                    }
                ).encode()
            )

        def __exit__(self, *args):
            pass

    monkeypatch.setattr('urllib.request.urlopen', lambda *args, **kwargs: Response())
    adapter = FiveAgentAdapter(
        'key',
        'http://localhost:1234/v1',
        'model',
        max_requests=1,
        event_path=tmp_path / 'events.jsonl',
    )
    assert adapter._call('role', {}) == {}
    assert adapter.prompt_tokens == 3
    assert adapter.completion_tokens == 2
    assert json.loads((tmp_path / 'events.jsonl').read_text(encoding='utf-8'))['requests'] == 1
    with pytest.raises(RuntimeError):
        adapter._call('role', {})


def test_invalid_candidate_budget(monkeypatch, tmp_path):
    adapter = FiveAgentAdapter('key', 'http://localhost:1234/v1', 'model')
    package = create_skill(tmp_path, 'demo')
    with pytest.raises(ValueError):
        adapter.candidates(Task('x', {}), {}, {}, [], package, 0)
