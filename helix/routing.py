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
