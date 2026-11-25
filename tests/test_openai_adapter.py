import io
import json

import pytest
from helix.core import create_skill, validate_package
from helix.evolution import Task
from helix.openai_adapter import OpenAIAdapter


def test_request_isolation_and_response(monkeypatch, tmp_path):
    calls = []

    class Response:
        def __enter__(self):
            return io.BytesIO(
                json.dumps(
                    {'choices': [{'message': {'content': json.dumps({'labels': {}})}}]}
                ).encode()
            )

        def __exit__(self, *args):
            pass

    def send(request, timeout):
        calls.append(json.loads(request.data))
        return Response()

    monkeypatch.setattr('urllib.request.urlopen', send)
    adapter = OpenAIAdapter('fake-key', 'http://localhost:9000/v1', 'model')
    skill = create_skill(tmp_path, 'echo')
    assert (
        adapter.observations(
            validate_package(skill), Task('x', {}, oracle_test='/secret/oracle'), {}
        )
        == {}
    )
    assert '/secret/oracle' not in json.dumps(calls)
    assert 'verdict' not in json.dumps(calls)


def test_requires_configuration(monkeypatch):
    monkeypatch.delenv('HELIX_API_KEY', raising=False)
    monkeypatch.delenv('HELIX_MODEL', raising=False)
    with pytest.raises(ValueError):
        OpenAIAdapter()


def test_rejects_insecure_remote_endpoint():
    with pytest.raises(ValueError):
        OpenAIAdapter('key', 'http://example.com/v1', 'model')
    with pytest.raises(ValueError):
        OpenAIAdapter('key', 'http://127.0.0.1:8000/v1', 'model', timeout=0)
    with pytest.raises(ValueError):
        OpenAIAdapter('key', 'http://127.0.0.1:8000/v1', 'model', max_requests=0)
    with pytest.raises(ValueError):
        OpenAIAdapter('key', 'http://127.0.0.1:8000/v1', 'model', max_reported_tokens=0)


def test_reads_candidate_files_as_utf8(monkeypatch, tmp_path):
    adapter = OpenAIAdapter('key', 'http://127.0.0.1:8000/v1', 'model')
    (tmp_path / 'SKILL.md').write_text('héllo', encoding='utf-8')
    (tmp_path / 'prompts').mkdir()
    (tmp_path / 'prompts' / 'system.md').write_text('世界', encoding='utf-8')

    seen = {}

    def call(role, data):
        seen.update(data)
        return {'candidates': []}

    monkeypatch.setattr(adapter, '_call', call)
    adapter.candidates(Task('x', {}), {}, {}, [], tmp_path, 1)
    assert seen['files']['SKILL.md'] == 'héllo'
    assert seen['files']['prompts/system.md'] == '世界'
