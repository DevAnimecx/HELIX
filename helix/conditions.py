"""Small declarative activation-condition language with explicit UNKNOWN."""

from __future__ import annotations

from typing import Any

MISSING = object()


def evaluate_condition(spec: dict, data: dict) -> bool | None:
    """Return True/False, or None when the named input is unavailable.

    Paths traverse dictionaries only; operations are declarative, with no
    ``eval``. Numeric comparisons reject booleans and incompatible values.
    ``exists`` is always decidable, including when the value itself is null.
    """

    if not isinstance(spec, dict):
        raise ValueError('Condition must be an object')
    if 'all' in spec or 'any' in spec:
        key = 'all' if 'all' in spec else 'any'
        if set(spec) != {key} or not isinstance(spec[key], list) or not spec[key]:
            raise ValueError('Invalid compound condition')
        values = [evaluate_condition(child, data) for child in spec[key]]
        if key == 'all':
            return False if False in values else None if None in values else True
        return True if True in values else None if None in values else False
    if (
        set(spec) - {'path', 'op', 'value'}
        or not isinstance(spec.get('path'), str)
        or not spec['path']
        or spec.get('op') not in {'exists', 'eq', 'ne', 'gt', 'gte', 'lt', 'lte', 'in'}
    ):
        raise ValueError('Invalid condition')
    operator = spec['op']
    path = spec['path']
    if operator == 'exists' and 'value' in spec:
        raise ValueError('exists accepts no value')
    if operator != 'exists' and 'value' not in spec:
        raise ValueError('Condition value required')
    value: Any = data
    for part in path.split('.'):
        if not part or not isinstance(value, dict) or part not in value:
            value = MISSING
            break
        value = value[part]
    if operator == 'exists':
        return value is not MISSING
    if value is MISSING:
        return None
    target = spec['value']
    if operator == 'eq':
        return type(value) is type(target) and value == target
    if operator == 'ne':
        return not (type(value) is type(target) and value == target)
    if operator == 'in':
        if not isinstance(target, list):
            raise ValueError('in requires an array')
        return any(type(value) is type(item) and value == item for item in target)
    if (
        isinstance(value, bool)
        or isinstance(target, bool)
        or not isinstance(value, (int, float))
        or not isinstance(target, (int, float))
    ):
        raise ValueError('Ordered comparison requires numbers')
    comparisons = {
        'gt': lambda: value > target,
        'gte': lambda: value >= target,
        'lt': lambda: value < target,
        'lte': lambda: value <= target,
    }
    return comparisons[operator]()


def evaluate_activations(
    conditions: dict[str, dict], data: dict, instruction_ids: set[str]
) -> dict[str, bool | None]:
    """Evaluate a condition map after checking every instruction ID exists."""

    if not set(conditions) <= instruction_ids:
        raise ValueError('Unknown instruction in activation map')
    return {key: evaluate_condition(spec, data) for key, spec in conditions.items()}
