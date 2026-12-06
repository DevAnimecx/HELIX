"""Deterministic coverage labels, revision questions, and diagnosis memory."""

from __future__ import annotations

import json
import sqlite3
from pathlib import Path
from typing import Any

from .core import Instruction

LABELS = {'FOLLOW', 'NOT_FOLLOW', 'NOT_COVERED'}


def judge(instructions: list[Instruction], trace: dict, observations: dict) -> dict[str, dict]:
    """Validate caller/adapter observations into coverage labels.

    No oracle or verifier verdict is accepted by this interface. Missing
    evidence becomes ``NOT_COVERED``, not proof that the condition was false.
    The ``trace`` parameter is retained for adapter compatibility; this
    function does not infer labels from it.
    """

    result: dict[str, dict] = {}
    for instruction in instructions:
        item = observations.get(instruction.id)
        if item is None:
            result[instruction.id] = {
                'label': 'NOT_COVERED',
                'evidence': 'No activation evidence available in execution trace.',
            }
            continue
        label, evidence = item.get('label'), item.get('evidence')
        if label not in LABELS or not isinstance(evidence, str) or not evidence.strip():
            raise ValueError(f'Invalid observation for {instruction.id}')
        result[instruction.id] = {'label': label, 'evidence': evidence}
    unknown = set(observations) - {instruction.id for instruction in instructions}
    if unknown:
        raise ValueError(f'Unknown instruction IDs: {sorted(unknown)}')
    return result


class Memory:
    """SQLite-backed diagnosis history. Contents may be sensitive."""

    def __init__(self, path: Path):
        path.parent.mkdir(parents=True, exist_ok=True)
        self.db = sqlite3.connect(path)
        self.db.execute(
            'CREATE TABLE IF NOT EXISTS diagnoses ('
            'id INTEGER PRIMARY KEY, '
            'skill TEXT NOT NULL, '
            'instruction TEXT NOT NULL, '
            'pattern TEXT NOT NULL, '
            'proposal TEXT NOT NULL, '
            'status TEXT NOT NULL DEFAULT "pending", '
            'outcome TEXT, '
            'created_at TEXT DEFAULT CURRENT_TIMESTAMP)'
        )
        self.db.commit()

    def add(self, skill: str, instruction: str, pattern: str, proposal: dict[str, Any]) -> int:
        cursor = self.db.execute(
            'INSERT INTO diagnoses(skill,instruction,pattern,proposal) VALUES(?,?,?,?)',
            (skill, instruction, pattern, json.dumps(proposal)),
        )
        self.db.commit()
        return int(cursor.lastrowid or 0)

    def resolve(self, diagnosis_id: int, improved: bool, outcome: str) -> None:
        cursor = self.db.execute(
            'UPDATE diagnoses SET status=?, outcome=? WHERE id=? AND status="pending"',
            ('accepted' if improved else 'rejected', outcome, diagnosis_id),
        )
        self.db.commit()
        if cursor.rowcount != 1:
            raise ValueError('Diagnosis does not exist or is already resolved')

    def count_pattern(self, pattern: str) -> int:
        row = self.db.execute(
            'SELECT COUNT(*) FROM diagnoses WHERE pattern=?', (pattern,)
        ).fetchone()
        return int(row[0]) if row else 0

    def close(self) -> None:
        self.db.close()

    def __enter__(self) -> Memory:
        return self

    def __exit__(self, *_: object) -> None:
        self.close()


def propose(
    instructions: list[Instruction], labels: dict, output_wrong: bool = False
) -> list[dict]:
    """Produce evidence-backed revision questions, not automatic patches."""

    output: list[dict] = []
    for instruction in instructions:
        item = labels[instruction.id]
        label = item['label']
        if label == 'NOT_FOLLOW':
            question = (
                'Would compliance change the output? Was missing context or ambiguity responsible?'
            )
            action = 'Investigate missing context or rewrite the instruction.'
        elif label == 'FOLLOW' and output_wrong:
            question = (
                'Is this instruction wrong, misleading, or insufficient for the observed failure?'
            )
            action = 'Investigate an instruction revision, constraint, or script.'
        elif label == 'NOT_COVERED':
            question = 'Is this situation relevant in production, and is activation observable?'
            action = 'Obtain evidence before adding or marking an instruction optional.'
        else:
            continue
        output.append(
            {
                'instruction_id': instruction.id,
                'label': label,
                'question': question,
                'action': action,
                'evidence': item['evidence'],
                'status': 'proposed',
            }
        )
    return output
