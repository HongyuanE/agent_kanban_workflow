#!/usr/bin/env python3
"""PostToolUse hook (matcher: ExitPlanMode). When a plan is approved, nudge the agent to
reflect it on the board via the board-append skill. Remind-only; never blocks."""
import sys, json
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent))
import _board


def main() -> int:
    try:
        json.load(sys.stdin)          # consume the event; content not needed
    except Exception:
        pass
    if not _board.board_exists():
        return 0                      # no board here — stay silent
    msg = ("A plan was just approved. Before implementing, reflect it on the Kanban board: "
           "use the board-append skill to turn the locked plan into cards and get sign-off. "
           "No work should escape agile-board/.")
    print(json.dumps({"hookSpecificOutput": {
        "hookEventName": "PostToolUse", "additionalContext": msg}}))
    return 0


if __name__ == "__main__":
    sys.exit(main())
