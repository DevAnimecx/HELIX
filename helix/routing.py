"""Explicit, deterministic hierarchy routing without a vector database."""

from __future__ import annotations

import json
import re
from dataclasses import dataclass, field
from pathlib import Path


def tokenize(text: str) -> set[str]:
    """Tokenize text into case-folded Unicode word tokens."""

    return set(re.findall(r'[\w]+', text.casefold(), flags=re.UNICODE))


@dataclass
class Route:
    """One hierarchy node with trigger tokens and an optional skill reference."""

    name: str
    triggers: list[str]
    children: list[Route] = field(default_factory=list)
    skill: str | None = None

    def __post_init__(self) -> None:
        if not self.name or not self.triggers or any(not item.strip() for item in self.triggers):
            raise ValueError('Route requires name and nonempty triggers')
        if self.skill is not None and (not isinstance(self.skill, str) or not self.skill.strip()):
            raise ValueError('Route skill must be a nonempty string or null')


def from_dict(data: dict) -> Route:
    """Build and validate a route tree from JSON-compatible data."""

    if not isinstance(data, dict):
        raise ValueError('Route must be an object')
    if set(data) - {'name', 'triggers', 'children', 'skill'}:
        raise ValueError('Unknown route fields')
    if not isinstance(data.get('name'), str) or not data['name'].strip():
        raise ValueError('Route name must be a nonempty string')
    if not isinstance(data.get('triggers'), list) or not all(
        isinstance(trigger, str) for trigger in data['triggers']
    ):
        raise ValueError('triggers must be strings')
    children = data.get('children', [])
    if not isinstance(children, list):
        raise ValueError('children must be a list')
    return Route(
        data['name'],
        data['triggers'],
        [from_dict(child) for child in children],
        data.get('skill'),
    )


class Hierarchy:
    """Match triggers at each node, then descend only into matching children.

    Exact token-set inclusion is used, not substring or semantic matching.
    Ambiguous matches are reported rather than resolved nondeterministically.
    Paths and declared skill references are data, not automatically executed code.
    """

    def __init__(self, roots: list[Route]):
        self.roots = roots

        def check(nodes: list[Route]) -> None:
            names = [node.name for node in nodes]
            if len(names) != len(set(names)):
                raise ValueError('Sibling names must be unique')
            for node in nodes:
                check(node.children)

        check(roots)

    @classmethod
    def load(cls, path: Path) -> Hierarchy:
        data = json.loads(path.read_text(encoding='utf-8'))
        if not isinstance(data, list):
            raise ValueError('Hierarchy must be a list')
        return cls([from_dict(item) for item in data])

    def match(self, text: str) -> list[dict]:
        """Return all matching routes, deepest first, with stable tie-breaking."""

        words = tokenize(text)
        results: list[dict] = []

        def visit(nodes: list[Route], path: list[str]) -> None:
            for node in nodes:
                matched = [
                    trigger
                    for trigger in node.triggers
                    if tokenize(trigger) and tokenize(trigger) <= words
                ]
                if not matched:
                    continue
                next_path = [*path, node.name]
                if node.skill is not None:
                    results.append(
                        {'skill': node.skill, 'path': next_path, 'matched_triggers': matched}
                    )
                visit(node.children, next_path)

        visit(self.roots, [])
        return sorted(results, key=lambda item: (-len(item['path']), item['skill'], item['path']))

    def select(self, text: str) -> dict | None:
        """Return the single deepest match, or raise ValueError if ambiguous."""

        matches = self.match(text)
        if not matches:
            return None
        depth = len(matches[0]['path'])
        best = [item for item in matches if len(item['path']) == depth]
        if len(best) > 1:
            raise ValueError('Ambiguous routes: ' + ', '.join(item['skill'] for item in best))
        return best[0]
