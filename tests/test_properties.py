"""Property-based checks for small deterministic primitives."""

import operator
import tempfile
from pathlib import Path

from helix.conditions import evaluate_condition
from helix.core import parse_skill
from helix.ecosystem import validate_contract
from helix.routing import tokenize
from helix.selection import allocate_budget, pareto_front
from hypothesis import given
from hypothesis import strategies as st

ORDERED = {
    'gt': operator.gt,
    'gte': operator.ge,
    'lt': operator.lt,
    'lte': operator.le,
}


def _leaf(value):
    return {'path': 'flag', 'op': 'eq', 'value': value}


@given(st.booleans(), st.booleans())
def test_compound_conditions_match_boolean_logic(first, second):
    leaves = [_leaf(first), _leaf(second)]
    assert evaluate_condition({'all': leaves}, {'flag': True}) == (first and second)
    assert evaluate_condition({'any': leaves}, {'flag': True}) == (first or second)


@given(st.text(min_size=1))
def test_missing_named_inputs_are_unknown_or_decidable(segment):
    path = 'root.' + segment
    assert evaluate_condition({'path': path, 'op': 'exists'}, {'root': {}}) is False
    assert evaluate_condition({'path': path, 'op': 'gt', 'value': 0}, {'root': {}}) is None


@given(st.integers(), st.integers())
def test_ordered_comparisons_match_python(left, right):
    for name, operation in ORDERED.items():
        spec = {'path': 'value', 'op': name, 'value': right}
        assert evaluate_condition(spec, {'value': left}) is operation(left, right)


@given(
    st.sampled_from(['low', 'medium', 'high']),
    st.integers(min_value=0, max_value=100),
    st.integers(min_value=0),
    st.integers(min_value=1, max_value=50),
)
def test_budget_allocation_stays_within_bounds(severity, attempts, successes, maximum):
    successes = min(successes, attempts)
    budget = allocate_budget(severity, successes, attempts, maximum)
    assert 1 <= budget <= maximum


def _dominates(left, right):
    return (
        left['validation'] >= right['validation']
        and left['productivity'] >= right['productivity']
        and (
            left['validation'] > right['validation'] or left['productivity'] > right['productivity']
        )
    )


@given(
    st.lists(
        st.tuples(
            st.integers(min_value=-5, max_value=5),
            st.integers(min_value=-5, max_value=5),
        ),
        max_size=10,
    )
)
def test_pareto_front_matches_definition(rows):
    items = [{'validation': first, 'productivity': second} for first, second in rows]
    expected = [
        item
        for index, item in enumerate(items)
        if not any(
            _dominates(other, item)
            for other_index, other in enumerate(items)
            if other_index != index
        )
    ]
    assert pareto_front(items, metrics=('validation', 'productivity')) == expected


@given(st.lists(st.integers(min_value=1, max_value=999), min_size=5, max_size=25, unique=True))
def test_parser_accepts_every_valid_instruction_count(ids):
    blocks = [
        f'INSTR-property-{number:03d}\n'
        'WHEN the input contains text\n'
        'THE SKILL SHALL return the text\n'
        'OUTPUT: a JSON object'
        for number in ids
    ]
    with tempfile.TemporaryDirectory(prefix='helix-property-') as temp:
        path = Path(temp) / 'SKILL.md'
        path.write_text('\n\n'.join(blocks) + '\n', encoding='utf-8', newline='\n')
        parsed = parse_skill(path)
    assert [instruction.id for instruction in parsed] == [
        f'INSTR-property-{number:03d}' for number in ids
    ]


@given(st.integers())
def test_integer_contract_accepts_all_integers(value):
    assert validate_contract(value, {'type': 'integer'}) == []


def test_bool_is_not_accepted_as_integer_or_number():
    assert validate_contract(True, {'type': 'integer'})
    assert validate_contract(False, {'type': 'number'})


@given(st.text())
def test_tokenization_is_idempotent(text):
    tokens = tokenize(text)
    assert tokenize(' '.join(sorted(tokens))) == tokens
