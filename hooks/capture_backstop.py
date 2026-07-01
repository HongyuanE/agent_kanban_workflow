#!/usr/bin/env python3
"""Stop hook (remind-only). If the working tree has source changes OUTSIDE the board but no
card sits in <board>/04_InProgress/, remind the agent to run board-append. Never blocks.
Latch: reminds at most once per wrap-cycle (a marker cleared by /wrap), so it doesn't nag
every stop. Robust to subdir/monorepo layouts and quoted (space/non-ASCII) paths."""
import sys, json, subprocess
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent))
import _board


def _board_prefix() -> str:
    """Board path relative to the git toplevel, e.g. 'agile-board/' or 'sub/agile-board/'."""
    board = _board.board_root()
    top = _board.git_toplevel(_board.project_root())
    try:
        rel = board.resolve().relative_to(top.resolve()) if top else Path(_board.BOARD_DIRNAME)
    except (ValueError, AttributeError):
        rel = Path(_board.BOARD_DIRNAME)
    return str(rel).replace("\\", "/").rstrip("/") + "/"


def _dirty_nonboard(top: Path, board_prefix: str) -> bool:
    """True if any changed path is outside the board. Uses -z (NUL-delimited) porcelain so
    spaces/non-ASCII/renames need no dequoting; for renames the record is old\\x00new."""
    try:
        out = subprocess.run(["git", "status", "--porcelain", "-z"], cwd=str(top),
                             capture_output=True, text=True, check=True).stdout
    except (subprocess.CalledProcessError, FileNotFoundError):
        return False
    fields = out.split("\x00")
    i = 0
    while i < len(fields):
        rec = fields[i]
        if not rec:
            i += 1
            continue
        status, path = rec[:2], rec[3:]
        if status[0] in ("R", "C"):      # rename/copy: next field is the destination path
            i += 1
            path = fields[i] if i < len(fields) else path
        i += 1
        p = path.replace("\\", "/")
        if p and not p.startswith(board_prefix):
            return True
    return False


def _inprogress_empty(board: Path) -> bool:
    ip = board / "04_InProgress"
    if not ip.is_dir():
        return True
    return not any(ip.glob("*.md"))


def main() -> int:
    if not _board.board_exists():
        return 0
    top = _board.git_toplevel(_board.project_root())
    if top is None:
        return 0
    board = _board.board_root()
    if not (_dirty_nonboard(top, _board_prefix()) and _inprogress_empty(board)):
        return 0
    marker = board / "_meta" / ".capture_reminded"
    if marker.exists():
        return 0                        # already reminded this wrap-cycle; don't nag
    try:
        marker.parent.mkdir(parents=True, exist_ok=True)
        marker.write_text("reminded\n", encoding="utf-8")
    except OSError:
        pass
    msg = ("Source files changed but no card is in agile-board/04_InProgress/. Consider using "
           "the board-append skill so this work is tracked before you stop.")
    print(json.dumps({"hookSpecificOutput": {
        "hookEventName": "Stop", "additionalContext": msg}}))
    return 0


if __name__ == "__main__":
    sys.exit(main())
