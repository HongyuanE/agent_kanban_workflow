#!/usr/bin/env python3
"""SessionStart hook (always-on, fail-open): re-inject this session's live-log checkpoint
(if a compaction just happened) and surface current board drift. Prints context to stdout
for injection into the session.

Multi-agent safe: several agents can run in ONE repo at once. The harness session_id
(delivered on stdin) is the per-session key. This hook:
  * stamps current_session_id.txt (legacy/back-compat) on a fresh/resumed start;
  * injects an authoritative `## Live-log session` block carrying THIS session's id +
    its per-session /log pointer path, so /log never has to trust the SHARED
    current_session_id.txt (which a parallel agent can clobber);
  * re-injects the PER-SESSION checkpoint `.claude/livelog/<sid>.checkpoint.md`
    (falling back to the legacy shared checkpoint) so a compaction restores THIS
    session's detail, not a parallel agent's.

The id is kept STABLE across compaction (same logical session): the legacy id file is only
(re)written on a fresh/resumed start, never on 'compact' (but the injected id below is
always emitted, since stdin carries the real id even on a compact start).

INERT until registered in settings.local.json (see .claude/hooks/REGISTER_v2_hooks.md).
Any error -> exit 0 (never block session start)."""
import json, subprocess, sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent))
import _board

ROOT = _board.project_root()

# --- [/log] read the harness session id (fail-open; never blocks) ---
src, sid = "", ""
try:
    raw = ""
    try:
        if not sys.stdin.isatty():
            raw = sys.stdin.read()
    except Exception:
        raw = ""
    hook = json.loads(raw) if raw.strip() else {}
    src = str(hook.get("source", ""))
    sid = str(hook.get("session_id", ""))
    idf = ROOT / ".claude" / "current_session_id.txt"
    # Fresh / resumed session -> new id. On 'compact' the session continues, so keep
    # whatever id is already there (preserves /log continuity across a compaction).
    if sid and src != "compact":
        idf.write_text(sid, encoding="utf-8")
except Exception:
    pass

ctx = []
try:
    # Authoritative, race-free "which session am I" signal for /log. The shared
    # current_session_id.txt can be overwritten by a parallel agent; this injected
    # value is THIS session's real id, so /log keys its per-session pointer off it.
    if sid:
        ctx.append(
            "## Live-log session\n"
            "- session_id: `%s`\n"
            "- /log pointer for THIS session: `.claude/livelog/%s.ptr` "
            "(per-session — do NOT use the shared current_session_log.txt)\n" % (sid, sid)
        )
    # Re-inject THIS session's checkpoint (per-session first, then legacy shared).
    per_chk = (ROOT / ".claude" / "livelog" / ("%s.checkpoint.md" % sid)) if sid else None
    legacy_chk = ROOT / ".claude" / "livelog_checkpoint.md"
    # With a session_id, re-inject ONLY this session's checkpoint — never the shared
    # legacy one (it could belong to a parallel agent). No sid -> legacy for back-compat.
    chk = (per_chk if (per_chk and per_chk.exists()) else None) if sid else legacy_chk
    if chk and chk.exists():
        # Re-inject a generous slice so design decisions + carryover survive a
        # compaction (the full log always persists on disk at the pointer path).
        ctx.append(chk.read_text(encoding="utf-8", errors="replace")[:14000])
    rec = _board.reconcile_path()
    if _board.board_exists() and rec.exists():
        out = subprocess.run([sys.executable, str(rec)], capture_output=True,
                             text=True, timeout=12, cwd=str(_board.project_root()))
        ctx.append("## Board drift at session start\n```\n" + (out.stdout or "")[:3000] + "\n```")
except Exception:
    pass
if ctx:
    print(json.dumps({"hookSpecificOutput": {"hookEventName": "SessionStart",
          "additionalContext": "\n\n".join(ctx)}}))
sys.exit(0)
