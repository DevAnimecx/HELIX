"""Local, deterministic ecosystem primitives for HELIX.

These facilities do not execute untrusted code or supply an LLM agent. They are
building blocks, not guarantees of autonomous healing or secure isolation.
"""

from __future__ import annotations

import copy
import hashlib
import json
import sqlite3
import time
from pathlib import Path
from typing import Any

from .core import Instruction, validate_package


class Registry:
    """Persistent failure signatures and a cross-branch event log."""

    def __init__(self, path: Path):
        path.parent.mkdir(parents=True, exist_ok=True)
        self.db = sqlite3.connect(path)
        self.db.executescript(
            'CREATE TABLE IF NOT EXISTS pathogens ('
            'id TEXT PRIMARY KEY, '
            'tag TEXT NOT NULL, '
            'conditions TEXT NOT NULL, '
            'test_expression TEXT NOT NULL, '
            'evidence TEXT NOT NULL, '
            'created REAL NOT NULL);'
            'CREATE TABLE IF NOT EXISTS events ('
            'seq INTEGER PRIMARY KEY AUTOINCREMENT, '
            'branch TEXT NOT NULL, '
            'tag TEXT NOT NULL, '
            'payload TEXT NOT NULL, '
            'created REAL NOT NULL);'
        )
        self.db.commit()

    def add_pathogen(
        self,
        tag: str,
        conditions: dict,
        test_expression: str,
        evidence: str,
    ) -> str:
        """Store a signature and trusted assertion expression; do not execute it here."""

        if (
            not isinstance(tag, str)
            or not tag.strip()
            or not isinstance(conditions, dict)
            or not conditions
            or not isinstance(test_expression, str)
            or not test_expression.strip()
            or not isinstance(evidence, str)
            or not evidence.strip()
        ):
            raise ValueError('All pathogen fields required')
        try:
            compile('assert ' + test_expression, '<pathogen>', 'exec')
        except SyntaxError as exc:
            raise ValueError('Pathogen expression is not valid Python') from exc
        canonical = json.dumps(
            {'tag': tag, 'conditions': conditions, 'test_expression': test_expression},
            sort_keys=True,
            separators=(',', ':'),
        )
        pathogen_id = 'PATHOGEN-' + hashlib.sha256(canonical.encode()).hexdigest()[:12]
        self.db.execute(
            'INSERT OR IGNORE INTO pathogens VALUES(?,?,?,?,?,?)',
            (
                pathogen_id,
                tag,
                json.dumps(conditions, sort_keys=True),
                test_expression,
                evidence,
                time.time(),
            ),
        )
        self.db.commit()
        return pathogen_id

    @staticmethod
    def _lookup(obj: Any, path: str) -> tuple[bool, Any]:
        for part in path.split('.'):
            if not isinstance(obj, dict) or part not in obj:
                return False, None
            obj = obj[part]
        return True, obj

    def matching(self, observation: dict) -> list[dict]:
        matches: list[dict] = []
        for pathogen_id, tag, conditions, expression, evidence in self.db.execute(
            'SELECT id,tag,conditions,test_expression,evidence FROM pathogens ORDER BY id'
        ):
            condition_map = json.loads(conditions)
            if all(
                found and value == expected
                for key, expected in condition_map.items()
                for found, value in [self._lookup(observation, key)]
            ):
                matches.append(
                    {
                        'id': pathogen_id,
                        'tag': tag,
                        'test_expression': expression,
                        'evidence': evidence,
                    }
                )
        return matches

    def publish(self, branch: str, tag: str, payload: dict) -> int:
        """Append an event and return its sequence number."""

        if not branch or not tag:
            raise ValueError('branch and tag required')
        cursor = self.db.execute(
            'INSERT INTO events(branch,tag,payload,created) VALUES(?,?,?,?)',
            (branch, tag, json.dumps(payload), time.time()),
        )
        self.db.commit()
        return int(cursor.lastrowid or 0)

    def events(self, after: int = 0, tag: str | None = None) -> list[dict]:
        """Read events after a cursor, optionally filtered by tag."""

        if after < 0:
            raise ValueError('Invalid cursor')
        query = 'SELECT seq,branch,tag,payload,created FROM events WHERE seq>?'
        args: list[Any] = [after]
        if tag is not None:
            query += ' AND tag=?'
            args.append(tag)
        query += ' ORDER BY seq'
        return [
            {
                'seq': row[0],
                'branch': row[1],
                'tag': row[2],
                'payload': json.loads(row[3]),
                'created': row[4],
            }
            for row in self.db.execute(query, args)
        ]

    def close(self) -> None:
        self.db.close()

    def __enter__(self) -> Registry:
        return self

    def __exit__(self, *_: object) -> None:
        self.close()


def resolve_environment(
    base: dict,
    environments: dict,
    name: str,
    allowed: dict[str, type],
) -> dict:
    """Merge declared environment parameters with explicit type checking.

    No expression evaluation, ambient environment access, or mutation of source data.
    """

    if name not in environments:
        raise ValueError('Unknown environment')
    result = copy.deepcopy(base)
    override = environments[name]
    if not isinstance(override, dict):
        raise ValueError('Environment override must be an object')
    for key, value in override.items():
        if key not in allowed or type(value) is not allowed[key]:
            raise ValueError(f'Invalid environment parameter: {key}')
        result[key] = copy.deepcopy(value)
    for key, value in result.items():
        if key not in allowed or type(value) is not allowed[key]:
            raise ValueError(f'Invalid base parameter: {key}')
    return result


def introspect(history: list[dict], instruction_id: str, recent: int = 3) -> dict:
    """Summarize historical labels for one instruction; do not infer intent."""

    if recent < 1:
        raise ValueError('recent must be positive')
    seen: list[str] = []
    for record in history:
        item = record.get('coverage', {}).get(instruction_id)
        if item:
            seen.append(item['label'])
    covered = [label for label in seen if label in ('FOLLOW', 'NOT_FOLLOW')]
    return {
        'instruction_id': instruction_id,
        'observations': len(seen),
        'follow_rate': covered.count('FOLLOW') / len(covered) if covered else None,
        'recent_labels': seen[-recent:],
        'recent_not_follow': seen[-recent:].count('NOT_FOLLOW'),
    }


def validate_contract(value: Any, contract: dict) -> list[str]:
    """Validate a basic JSON-compatible contract subset. No implicit coercion."""

    types: dict[str, type | tuple[type, ...]] = {
        'object': dict,
        'array': list,
        'string': str,
        'number': (int, float),
        'integer': int,
        'boolean': bool,
        'null': type(None),
    }
    errors: list[str] = []

    def visit(obj: Any, spec: dict, path: str) -> None:
        expected_type = spec.get('type')
        if expected_type not in types:
            errors.append(f'{path}: unknown contract type {expected_type}')
            return
        if not isinstance(obj, types[expected_type]) or (
            expected_type in ('number', 'integer') and isinstance(obj, bool)
        ):
            errors.append(f'{path}: expected {expected_type}')
            return
        if expected_type == 'object' and isinstance(obj, dict):
            properties = spec.get('properties', {})
            for key in spec.get('required', []):
                if key not in obj:
                    errors.append(f'{path}.{key}: missing')
            for key, child in properties.items():
                if key in obj:
                    visit(obj[key], child, f'{path}.{key}')
            if spec.get('additionalProperties') is False:
                for key in obj.keys() - properties.keys():
                    errors.append(f'{path}.{key}: unexpected')
        if expected_type == 'array' and 'items' in spec and isinstance(obj, list):
            for index, item in enumerate(obj):
                visit(item, spec['items'], f'{path}[{index}]')

    visit(value, contract, '$')
    return errors


def render_instruction(instruction: Instruction) -> str:
    """Render one instruction in the canonical block format."""

    lines = [
        instruction.id,
        'WHEN ' + instruction.when,
        'THE SKILL SHALL ' + instruction.behavior,
    ]
    lines.extend('CONSTRAINT: ' + constraint for constraint in instruction.constraints)
    if instruction.output:
        lines.append('OUTPUT: ' + instruction.output)
    return '\n'.join(lines)


def crossover_instructions(parent_a: Path, parent_b: Path, take_b: set[str]) -> str:
    """Recombine existing IDs, preserving the union.

    Conflicting IDs are chosen explicitly through ``take_b``. Returns candidate
    ``SKILL.md`` content only. The caller must stage, validate, test, and
    evaluate it before acceptance. Scripts and tests are not combined here.
    """

    a = {instruction.id: instruction for instruction in validate_package(parent_a)}
    b = {instruction.id: instruction for instruction in validate_package(parent_b)}
    if not take_b <= set(b):
        raise ValueError('Selected instruction not found in parent B')
    ids = sorted(set(a) | set(b))
    if not 5 <= len(ids) <= 25:
        raise ValueError('Crossover violates instruction count')
    selected = [
        b[instruction_id]
        if instruction_id in take_b or instruction_id not in a
        else a[instruction_id]
        for instruction_id in ids
    ]
    return '\n\n'.join(map(render_instruction, selected)) + '\n'
