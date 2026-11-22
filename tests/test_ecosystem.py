import pytest
from helix.core import create_skill, parse_skill
from helix.ecosystem import (
    Registry,
    crossover_instructions,
    introspect,
    resolve_environment,
    validate_contract,
)


def test_registry_match_and_broadcast(tmp_path):
    with Registry(tmp_path / 'registry.sqlite') as registry:
        pathogen_id = registry.add_pathogen(
            'null',
            {'input.column': 3, 'input.value': None},
            'output is not None',
            'trace 1',
        )
        assert registry.matching({'input': {'column': 3, 'value': None}})[0]['id'] == pathogen_id
        assert not registry.matching({'input': {'column': 2, 'value': None}})
        sequence = registry.publish('a', 'rewrite', {'instruction': 'INSTR-a-001'})
        assert registry.events(0)[0]['seq'] == sequence
        assert not registry.events(sequence)
        assert registry.events(0, tag='other') == []

    with Registry(tmp_path / 'registry.sqlite') as registry:
        assert len(registry.events()) == 1


def test_registry_validation(tmp_path):
    with Registry(tmp_path / 'registry.sqlite') as registry:
        with pytest.raises(ValueError):
            registry.add_pathogen('', {'input': 1}, 'True', 'evidence')
        with pytest.raises(ValueError):
            registry.add_pathogen('x', {}, 'True', 'evidence')
        with pytest.raises(ValueError):
            registry.add_pathogen('x', {'input': 1}, 'not valid python !', 'evidence')
        with pytest.raises(ValueError):
            registry.publish('', 'tag', {})
        with pytest.raises(ValueError):
            registry.events(-1)


def test_environment_strict_and_introspection():
    assert resolve_environment(
        {'threshold': 5}, {'prod': {'threshold': 50}}, 'prod', {'threshold': int}
    ) == {'threshold': 50}
    with pytest.raises(ValueError):
        resolve_environment({}, {'prod': {'threshold': True}}, 'prod', {'threshold': int})
    with pytest.raises(ValueError):
        resolve_environment({}, {}, 'missing', {'threshold': int})
    history = [
        {'coverage': {'x': {'label': 'FOLLOW'}}},
        {'coverage': {'x': {'label': 'NOT_FOLLOW'}}},
        {'coverage': {}},
    ]
    summary = introspect(history, 'x')
    assert summary['follow_rate'] == 0.5
    assert summary['recent_labels'] == ['FOLLOW', 'NOT_FOLLOW']
    assert summary['recent_not_follow'] == 1
    assert introspect([], 'x')['follow_rate'] is None
    with pytest.raises(ValueError):
        introspect([], 'x', recent=0)


def test_contract_nested():
    spec = {
        'type': 'object',
        'required': ['value'],
        'properties': {
            'value': {'type': 'integer'},
            'items': {'type': 'array', 'items': {'type': 'string'}},
        },
        'additionalProperties': False,
    }
    assert not validate_contract({'value': 1}, spec)
    assert len(validate_contract({'value': True, 'extra': 1}, spec)) == 2
    assert validate_contract({'value': 1, 'items': [1]}, spec)
    assert not validate_contract({'value': 1, 'items': ['ok']}, spec)
    assert validate_contract(1, {'type': 'unknown'})


def test_instruction_crossover(tmp_path):
    a = create_skill(tmp_path / 'a', 'echo')
    b = create_skill(tmp_path / 'b', 'echo')
    skill = b / 'SKILL.md'
    skill.write_text(
        skill.read_text(encoding='utf-8').replace(
            'preserve uppercase characters', 'retain uppercase characters'
        ),
        encoding='utf-8',
    )
    content = crossover_instructions(a, b, {'INSTR-echo-002'})
    result = tmp_path / 'result.md'
    result.write_text(content, encoding='utf-8')
    assert parse_skill(result)[1].behavior == 'retain uppercase characters'
    with pytest.raises(ValueError):
        crossover_instructions(a, b, {'INSTR-echo-999'})
