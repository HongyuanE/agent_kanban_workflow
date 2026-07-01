"""Compute next free card IDs by scanning the whole board.
Story IDs (S###) and Epic IDs (E##) are SEPARATE counters by design — the board-append
skill assigns from whichever counter fits the work."""
from __future__ import annotations
import re
from pathlib import Path

_S = re.compile(r'\bS(\d+)\b')
_E = re.compile(r'\bE(\d+)\b')


def _max(board: Path, pat: re.Pattern) -> int:
    hi = 0
    for p in board.rglob("*.md"):
        m = pat.search(p.name)
        if m:
            hi = max(hi, int(m.group(1)))
    return hi


def next_story_id(board: Path) -> str:
    return f"S{_max(board, _S) + 1}"


def next_epic_id(board: Path) -> str:
    return f"E{_max(board, _E) + 1}"
