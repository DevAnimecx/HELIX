import json

import pytest
from helix.conditions import evaluate_activations, evaluate_condition
from helix.core import create_skill, parse_skill, validate_package


def test_three_valued_activations():
    assert (
        evaluate_condition({'path': 'input.n', 'op': 'gt', 'value': 2}, {'input': {'n': 3}}) is True
    )
    assert evaluate_condition({'path': 'input.n', 'op': 'gt', 'value': 2}, {'input': {}}) is None
    assert evaluate_condition({'path': 'input.n', 'op': 'exists'}, {'input': {'n': None}}) is True
    assert (
        evaluate_condition(
            {'all': [{'path': 'x', 'op': 'eq', 'value': 1}, {'path': 'y', 'op': 'exists'}]},
            {'x': 1},
        )
        is False
    )
    assert (
        evaluate_condition(
            {'any': [{'path': 'x', 'op': 'eq', 'value': 1}, {'path': 'y', 'op': 'eq', 'value': 0}]},
            {'x': 0},
        )
        is None
    )
    assert evaluate_condition({'path': 'x', 'op': 'eq', 'value': 1}, {'x': True}) is False


def test_condition_validation_and_membership():
    with pytest.raises(ValueError):
        evaluate_condition({'path': 'x', 'op': 'gt', 'value': True}, {'x': 1})
    with pytest.raises(ValueError):
        evaluate_condition({'path': 'x', 'op': 'exists', 'value': 1}, {'x': 1})
    with pytest.raises(ValueError):
        evaluate_condition({'path': 'x', 'op': 'in', 'value': 'abc'}, {'x': 'a'})
    assert evaluate_condition({'path': 'x', 'op': 'in', 'value': [1, 2]}, {'x': 2}) is True
    assert evaluate_condition({'path': 'x', 'op': 'ne', 'value': 1}, {'x': 2}) is True
    with pytest.raises(ValueError):
        evaluate_activations({'bad': {'path': 'x', 'op': 'exists'}}, {}, {'valid'})


def test_optional_package_conditions(tmp_path):
    path = create_skill(tmp_path, 'sample')
    conditions = path / '.helix' / 'conditions.json'
    conditions.write_text(
        json.dumps({'INSTR-sample-001': {'path': 'input.text', 'op': 'exists'}}),
        encoding='utf-8',
    )
    assert len(validate_package(path)) == 5
    conditions.write_text(
        json.dumps({'INSTR-unknown-999': {'path': 'input.text', 'op': 'exists'}}),
        encoding='utf-8',
    )
    with pytest.raises(ValueError):
        validate_package(path)


def test_parser_accepts_crlf_and_ignores_comments(tmp_path):
    path = create_skill(tmp_path, 'sample')
    skill_file = path / 'SKILL.md'
    content = skill_file.read_text(encoding='utf-8')
    skill_file.write_text(
        '# leading comment\n\n' + content.replace('\n', '\r\n'),
        encoding='utf-8',
        newline='',
    )
    assert len(parse_skill(skill_file)) == 5
