import io
import json
import urllib.error

import pytest
from helix.evolution import Task
from helix.openai_adapter import OpenAIAdapter
from helix.schemas import (
    AdapterResponseError,
    validate_assertions_payload,
    validate_budget_payload,
    validate_candidates_payload,
    validate_labels_payload,
    validate_meta_candidates_payload,
    validate_role_object,
)


def test_label_payload_validation():
    assert validate_labels_payload(
        {'labels': {'INSTR-a-001': {'label': 'FOLLOW', 'evidence': 'observed'}}}
    ) == {'INSTR-a-001': {'label': 'FOLLOW', 'evidence': 'observed'}}
    with pytest.raises(AdapterResponseError):
        validate_labels_payload({})
    with pytest.raises(AdapterResponseError):
        validate_labels_payload({'labels': {'INSTR-a-001': {'label': 'MAYBE', 'evidence': 'x'}}})
    with pytest.raises(AdapterResponseError):
        validate_labels_payload({'labels': {'INSTR-a-001': {'label': 'FOLLOW', 'evidence': ''}}})


def test_candidate_payload_validation_and_budget():
    candidate = {
        'target_file': 'scripts/run.py',
        'content': 'print(1)',
        'evidence_refs': ['observed'],
        'rationale': 'fix',
    }
    assert validate_candidates_payload({'candidates': [candidate]}, 1) == [candidate]
    with pytest.raises(AdapterResponseError):
        validate_candidates_payload({'candidates': [candidate, candidate]}, 1)
    with pytest.raises(ValueError):
        validate_candidates_payload({'candidates': []}, 0)
    with pytest.raises(AdapterResponseError):
        validate_candidates_payload({'candidates': [{**candidate, 'target_file': '../escape'}]}, 1)
    with pytest.raises(AdapterResponseError):
        validate_candidates_payload({'candidates': [{**candidate, 'evidence_refs': []}]}, 1)
    with pytest.raises(AdapterResponseError):
        validate_meta_candidates_payload({'candidates': [candidate]}, 1)


def test_assertion_and_budget_validation():
    assert validate_assertions_payload(
        {'assertions': [{'name': 'same', 'expression': 'output == inputs'}]}
    ) == [{'name': 'same', 'expression': 'output == inputs'}]
    with pytest.raises(AdapterResponseError):
        validate_assertions_payload({'assertions': [{'name': 'same', 'expression': 'not valid !'}]})
    with pytest.raises(AdapterResponseError):
        validate_assertions_payload(
            {'assertions': [{'name': 'same', 'expression': 'True\nimport os'}]}
        )
    with pytest.raises(AdapterResponseError):
        validate_assertions_payload(
            {
                'assertions': [
                    {'name': 'same', 'expression': 'True'},
                    {'name': 'same', 'expression': 'True'},
                ]
            }
        )
    assert validate_budget_payload({'budget': 2}, 5) == 2
    assert validate_budget_payload({'budget': 99}, 5) is None
    assert validate_budget_payload({'budget': True}, 5) is None
    assert validate_budget_payload({}, 5) is None
    assert validate_role_object({'ok': True}, 'Analyzer') == {'ok': True}
    with pytest.raises(AdapterResponseError):
        validate_role_object([], 'Analyzer')


def test_candidate_and_label_edge_cases():
    candidate = {
        'target_file': 'meta/strategy.md',
        'content': 'text',
        'evidence_refs': ['observed'],
        'rationale': '',
    }
    assert validate_meta_candidates_payload({'candidates': [candidate]}, 1) == [candidate]
    with pytest.raises(AdapterResponseError):
        validate_candidates_payload({'candidates': [{**candidate, 'target_file': '/absolute'}]}, 1)
    with pytest.raises(AdapterResponseError):
        validate_labels_payload({'labels': {1: {'label': 'FOLLOW', 'evidence': 'x'}}})
    with pytest.raises(AdapterResponseError):
        validate_labels_payload({'labels': {'INSTR-a-001': {'label': 'FOLLOW'}}})


class _Response:
    def __init__(self, payload):
        self.payload = payload

    def __enter__(self):
        return io.BytesIO(json.dumps(self.payload).encode())

    def __exit__(self, *args):
        pass


def test_adapter_rejects_malformed_model_payload(monkeypatch):
    adapter = OpenAIAdapter('key', 'http://localhost:9000/v1', 'model')
    monkeypatch.setattr(adapter, '_call', lambda role, data: {'labels': 'not-an-object'})
    with pytest.raises(AdapterResponseError):
        adapter.observations([], Task('x', {}), {})


def test_adapter_retries_transient_failures(monkeypatch, tmp_path):
    adapter = OpenAIAdapter(
        'key',
        'http://localhost:9000/v1',
        'model',
        max_retries=1,
        retry_backoff=0,
    )
    calls = []

    def send(request, timeout):
        calls.append(request)
        if len(calls) == 1:
            raise urllib.error.URLError('temporary')
        return _Response({'choices': [{'message': {'content': '{}'}}]})

    monkeypatch.setattr('urllib.request.urlopen', send)
    assert adapter._call('role', {}) == {}
    assert adapter.requests == 2
    assert len(calls) == 2


def test_adapter_does_not_retry_client_errors(monkeypatch):
    adapter = OpenAIAdapter(
        'key',
        'http://localhost:9000/v1',
        'model',
        max_retries=3,
        retry_backoff=0,
    )
    calls = []

    def send(request, timeout):
        calls.append(request)
        raise urllib.error.HTTPError('http://localhost', 400, 'bad request', {}, None)

    monkeypatch.setattr('urllib.request.urlopen', send)
    with pytest.raises(RuntimeError, match='HTTP 400'):
        adapter._call('role', {})
    assert adapter.requests == 1
    assert len(calls) == 1


def test_adapter_reports_retry_exhaustion(monkeypatch):
    adapter = OpenAIAdapter(
        'key',
        'http://localhost:9000/v1',
        'model',
        max_retries=1,
        retry_backoff=0,
    )
    calls = []

    def send(request, timeout):
        calls.append(request)
        raise urllib.error.URLError('provider down')

    monkeypatch.setattr('urllib.request.urlopen', send)
    with pytest.raises(RuntimeError, match='after 2 attempt'):
        adapter._call('role', {})
    assert adapter.requests == 2
    assert len(calls) == 2


def test_adapter_rejects_malformed_response_json(monkeypatch):
    adapter = OpenAIAdapter('key', 'http://localhost:9000/v1', 'model')
    monkeypatch.setattr(
        'urllib.request.urlopen',
        lambda request, timeout: _Response({'choices': [{'message': {'content': '{not json'}}]}),
    )
    with pytest.raises(RuntimeError, match='validation'):
        adapter._call('role', {})


def test_adapter_bounds_response_size(monkeypatch):
    adapter = OpenAIAdapter(
        'key',
        'http://localhost:9000/v1',
        'model',
        max_response_bytes=64,
    )
    monkeypatch.setattr(
        'urllib.request.urlopen',
        lambda request, timeout: _Response(
            {'choices': [{'message': {'content': json.dumps({'value': 'x' * 200})}}]}
        ),
    )
    with pytest.raises(RuntimeError, match='exceeded 64 bytes'):
        adapter._call('role', {})


@pytest.mark.parametrize(
    'payload',
    [
        [],
        {'choices': []},
        {'choices': [{}]},
        {'choices': [{'message': {'content': None}}]},
        {'choices': [{'message': {'content': '[]'}}]},
    ],
)
def test_adapter_rejects_malformed_provider_envelopes(monkeypatch, payload):
    adapter = OpenAIAdapter('key', 'http://localhost:9000/v1', 'model')
    monkeypatch.setattr(
        'urllib.request.urlopen',
        lambda request, timeout: _Response(payload),
    )
    with pytest.raises(RuntimeError, match='validation'):
        adapter._call('role', {})


def test_adapter_enforces_request_and_token_budgets(monkeypatch):
    adapter = OpenAIAdapter(
        'key',
        'http://localhost:9000/v1',
        'model',
        max_requests=1,
    )
    monkeypatch.setattr(
        'urllib.request.urlopen',
        lambda request, timeout: _Response({'choices': [{'message': {'content': '{}'}}]}),
    )
    assert adapter._call('role', {}) == {}
    with pytest.raises(RuntimeError, match='request budget'):
        adapter._call('role', {})

    token_adapter = OpenAIAdapter(
        'key',
        'http://localhost:9000/v1',
        'model',
        max_reported_tokens=10,
    )
    token_adapter.prompt_tokens = 10
    with pytest.raises(RuntimeError, match='token budget'):
        token_adapter._call('role', {})


def test_adapter_honors_retry_after(monkeypatch):
    adapter = OpenAIAdapter(
        'key',
        'http://localhost:9000/v1',
        'model',
        max_retries=1,
        retry_backoff=0.5,
    )
    calls = []

    def send(request, timeout):
        calls.append(request)
        if len(calls) == 1:
            raise urllib.error.HTTPError(
                'http://localhost',
                429,
                'rate limited',
                {'Retry-After': '7'},
                None,
            )
        return _Response({'choices': [{'message': {'content': '{}'}}]})

    sleeps = []
    monkeypatch.setattr('urllib.request.urlopen', send)
    monkeypatch.setattr('helix.openai_adapter.time.sleep', sleeps.append)
    assert adapter._call('role', {}) == {}
    assert sleeps == [7.0]


def test_adapter_caps_retry_after(monkeypatch):
    adapter = OpenAIAdapter(
        'key',
        'http://localhost:9000/v1',
        'model',
        max_retries=1,
        retry_backoff=0.5,
        max_retry_delay=2.5,
    )
    calls = []

    def send(request, timeout):
        calls.append(request)
        if len(calls) == 1:
            raise urllib.error.HTTPError(
                'http://localhost',
                503,
                'unavailable',
                {'Retry-After': '7'},
                None,
            )
        return _Response({'choices': [{'message': {'content': '{}'}}]})

    sleeps = []
    monkeypatch.setattr('urllib.request.urlopen', send)
    monkeypatch.setattr('helix.openai_adapter.time.sleep', sleeps.append)
    assert adapter._call('role', {}) == {}
    assert sleeps == [2.5]


def test_adapter_falls_back_for_invalid_retry_after(monkeypatch):
    adapter = OpenAIAdapter(
        'key',
        'http://localhost:9000/v1',
        'model',
        max_retries=1,
        retry_backoff=0.25,
    )
    calls = []

    def send(request, timeout):
        calls.append(request)
        if len(calls) == 1:
            raise urllib.error.HTTPError(
                'http://localhost',
                500,
                'server error',
                {'Retry-After': 'later'},
                None,
            )
        return _Response({'choices': [{'message': {'content': '{}'}}]})

    sleeps = []
    monkeypatch.setattr('urllib.request.urlopen', send)
    monkeypatch.setattr('helix.openai_adapter.time.sleep', sleeps.append)
    assert adapter._call('role', {}) == {}
    assert sleeps == [0.25]


def test_adapter_rejects_invalid_retry_configuration():
    with pytest.raises(ValueError):
        OpenAIAdapter('key', 'http://localhost:9000/v1', 'model', max_retries=-1)
    with pytest.raises(ValueError):
        OpenAIAdapter('key', 'http://localhost:9000/v1', 'model', retry_backoff=-1)
    for delay in (-1, float('nan'), float('inf'), True):
        with pytest.raises(ValueError, match='max_retry_delay'):
            OpenAIAdapter(
                'key',
                'http://localhost:9000/v1',
                'model',
                max_retry_delay=delay,
            )
    for size in (0, -1, True, 1.5):
        with pytest.raises(ValueError, match='max_response_bytes'):
            OpenAIAdapter(
                'key',
                'http://localhost:9000/v1',
                'model',
                max_response_bytes=size,
            )
