#!/usr/bin/env python3
"""PostToolUse hook (matcher: Write). If a plan file was just written under
docs/superpowers/plans/, nudge the agent to run board-append. Remind-only."""
import sys, json
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent))
import _board


def main() -> int:
    try:
        event = json.load(sys.stdin)
    except Exception:
        return 0
    if not _board.board_exists():
        return 0
    raw = ((event.get("tool_input") or {}).get("file_path") or "").replace("\\", "/")
    path = raw.lower()                # Windows FS is case-insensitive
    if "docs/superpowers/plans/" not in path or not path.endswith(".md"):
        return 0
    msg = (f"A plan file was just written ({raw}). Reflect it on the Kanban board: use the "
           "board-append skill to create cards from the locked plan and get sign-off.")
    print(json.dumps({"hookSpecificOutput": {
        "hookEventName": "PostToolUse", "additionalContext": msg}}))
    return 0


if __name__ == "__main__":
    sys.exit(main())
