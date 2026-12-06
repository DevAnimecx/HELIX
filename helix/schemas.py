"""Explicit validation for adapter responses.

Model output is untrusted. These validators reject malformed shapes before the
engine sees them, while keeping the deterministic evidence, file-scope, test,
and validation gates authoritative. They do not execute candidate code.
"""

from __future__ import annotations

import ast
from typing import Any

from .diagnostics import LABELS


class AdapterResponseError(ValueError):
    """Raised when an adapter returns a payload that violates its contract."""


def _object(value: Any, name: str) -> dict[str, Any]:
    if not isinstance(value, dict):
        raise AdapterResponseError(f'{name} must be a JSON object')
    return value


def _nonempty_string(value: Any, name: str) -> str:
    if not isinstance(value, str) or not value.strip():
        raise AdapterResponseError(f'{name} must be a nonempty string')
    return value


def _candidate_items(
    payload: Any,
    limit: int,
    *,
    meta: bool = False,
) -> list[dict[str, Any]]:
    data = _object(payload, 'candidate response')
    items = data.get('candidates')
    if not isinstance(items, list):
        raise AdapterResponseError('candidates must be a list')
    if len(items) > limit:
        raise AdapterResponseError(f'candidate response exceeds the requested budget of {limit}')
    result: list[dict[str, Any]] = []
    for index, item in enumerate(items):
        entry = _object(item, f'candidates[{index}]')
        target = _nonempty_string(entry.get('target_file'), f'candidates[{index}].target_file')
        if target.startswith('/') or '..' in target.split('/'):
            raise AdapterResponseError(
                f'candidates[{index}].target_file must be a relative package path'
            )
        if meta and not target.startswith('meta/'):
            raise AdapterResponseError(
                f'candidates[{index}].target_file must target meta/ for a meta candidate'
            )
        content = entry.get('content')
        if not isinstance(content, str):
            raise AdapterResponseError(f'candidates[{index}].content must be a string')
        evidence = entry.get('evidence_refs')
        if (
            not isinstance(evidence, list)
            or not evidence
            or any(
                not isinstance(reference, str) or not reference.strip() for reference in evidence
            )
        ):
            raise AdapterResponseError(
                f'candidates[{index}].evidence_refs must be a nonempty list of strings'
            )
        rationale = entry.get('rationale', '')
        if not isinstance(rationale, str):
            raise AdapterResponseError(f'candidates[{index}].rationale must be a string')
        result.append(
            {
                'target_file': target,
                'content': content,
                'evidence_refs': evidence,
                'rationale': rationale,
            }
        )
    return result


def validate_candidates_payload(payload: Any, limit: int) -> list[dict[str, Any]]:
    """Validate a proposer response and enforce its candidate budget."""

    if isinstance(limit, bool) or not isinstance(limit, int) or limit < 1:
        raise ValueError('limit must be a positive integer')
    return _candidate_items(payload, limit)


def validate_meta_candidates_payload(payload: Any, limit: int) -> list[dict[str, Any]]:
    """Validate a meta-candidate response; targets must stay under ``meta/``."""

    if isinstance(limit, bool) or not isinstance(limit, int) or limit < 1:
        raise ValueError('limit must be a positive integer')
    return _candidate_items(payload, limit, meta=True)


def validate_labels_payload(payload: Any) -> dict[str, dict[str, str]]:
    """Validate coverage-label observations without accepting a verdict."""

    data = _object(payload, 'observation response')
    labels = data.get('labels')
    if not isinstance(labels, dict):
        raise AdapterResponseError('labels must be an object')
    result: dict[str, dict[str, str]] = {}
    for instruction_id, item in labels.items():
        if not isinstance(instruction_id, str) or not instruction_id.strip():
            raise AdapterResponseError('label keys must be nonempty instruction IDs')
        entry = _object(item, f'labels[{instruction_id}]')
        label = entry.get('label')
        if label not in LABELS:
            raise AdapterResponseError(
                f'labels[{instruction_id}].label must be one of {sorted(LABELS)}'
            )
        evidence = _nonempty_string(entry.get('evidence'), f'labels[{instruction_id}].evidence')
        result[instruction_id] = {'label': label, 'evidence': evidence}
    return result


def validate_assertions_payload(payload: Any) -> list[dict[str, str]]:
    """Validate assertion proposals and reject invalid Python syntax."""

    data = _object(payload, 'assertion response')
    items = data.get('assertions')
    if not isinstance(items, list):
        raise AdapterResponseError('assertions must be a list')
    result: list[dict[str, str]] = []
    names: set[str] = set()
    for index, item in enumerate(items):
        entry = _object(item, f'assertions[{index}]')
        name = _nonempty_string(entry.get('name'), f'assertions[{index}].name')
        expression = _nonempty_string(entry.get('expression'), f'assertions[{index}].expression')
        if name in names:
            raise AdapterResponseError(f'assertions[{index}].name is duplicated')
        try:
            ast.parse(expression, mode='eval')
        except SyntaxError as exc:
            raise AdapterResponseError(
                f'assertions[{index}].expression must be a single Python expression'
            ) from exc
        names.add(name)
        result.append({'name': name, 'expression': expression})
    return result


def validate_budget_payload(payload: Any, maximum: int) -> int | None:
    """Return a bounded allocation or ``None`` when the model omitted it.

    A malformed or out-of-range value is treated as unsupported rather than
    silently trusted; the caller falls back to its deterministic maximum.
    """

    if isinstance(maximum, bool) or not isinstance(maximum, int) or maximum < 1:
        raise ValueError('maximum must be a positive integer')
    data = _object(payload, 'allocation response')
    if 'budget' not in data:
        return None
    budget = data['budget']
    if isinstance(budget, bool) or not isinstance(budget, int):
        return None
    if not 1 <= budget <= maximum:
        return None
    return budget


def validate_role_object(payload: Any, role: str) -> dict[str, Any]:
    """Require a JSON object from an intermediate model role."""

    return _object(payload, f'{role} response')
