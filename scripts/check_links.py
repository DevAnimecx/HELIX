#!/usr/bin/env python3
"""Check that relative Markdown links in project documentation resolve.

This intentionally performs no network requests. External HTTP links, mail
links, and fragment-only links are skipped; relative file targets are checked
from the containing document's directory. Fenced code blocks and inline code
spans are ignored so examples do not produce false positives.
"""

from __future__ import annotations

import re
import sys
from pathlib import Path
from urllib.parse import unquote

ROOT = Path(__file__).resolve().parents[1]
FENCE = re.compile(r'^\s*(```|~~~)')
INLINE_CODE = re.compile(r'`[^`]*`')
MARKDOWN_LINK = re.compile(r'!?\[[^\]]*\]\(\s*([^)\s]+)(?:\s+["\'][^"\']*["\'])?\s*\)')
HTML_LINK = re.compile(
    r'<(?:img|a|source)\b[^>]*?\b(?:src|href)\s*=\s*["\']([^"\']+)["\']',
    re.IGNORECASE,
)
EXTERNAL = re.compile(r'^(?:[a-zA-Z][a-zA-Z0-9+.-]*:|//)')


def documentation_files() -> list[Path]:
    return sorted(
        {
            *ROOT.glob('*.md'),
            *(ROOT / 'docs').rglob('*.md'),
            *(ROOT / '.github').rglob('*.md'),
        }
    )


def links_in(path: Path) -> list[tuple[int, str]]:
    links: list[tuple[int, str]] = []
    in_fence = False
    for number, line in enumerate(path.read_text(encoding='utf-8').splitlines(), 1):
        if FENCE.match(line):
            in_fence = not in_fence
            continue
        if in_fence:
            continue
        line = INLINE_CODE.sub('', line)
        for target in [*MARKDOWN_LINK.findall(line), *HTML_LINK.findall(line)]:
            links.append((number, target.strip()))
    return links


def resolve(document: Path, target: str) -> Path | None:
    target = unquote(target.split('#', 1)[0].split('?', 1)[0])
    if not target or target.startswith('#') or EXTERNAL.match(target):
        return None
    if target.startswith('/'):
        return ROOT / target.lstrip('/')
    return document.parent / target


def main() -> int:
    errors: list[str] = []
    checked = 0
    for document in documentation_files():
        if not document.is_file():
            continue
        for line_number, target in links_in(document):
            resolved = resolve(document, target)
            if resolved is None:
                continue
            checked += 1
            if not resolved.exists():
                errors.append(
                    f'{document.relative_to(ROOT)}:{line_number}: missing target {target!r}'
                )
    if errors:
        print('\n'.join(errors), file=sys.stderr)
        print(f'Broken links: {len(errors)} of {checked} checked.', file=sys.stderr)
        return 1
    print(f'Checked {checked} relative links in {len(documentation_files())} files.')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
