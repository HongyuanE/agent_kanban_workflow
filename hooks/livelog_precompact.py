#!/usr/bin/env python3
"""PreCompact hook (always-on, fail-open): snapshot the live session log + a board digest
to a PER-SESSION checkpoint so compaction can't erase early-session detail.

Multi-agent safe: several agents can run in ONE repo at once, so the checkpoint + the
log pointer are keyed by the harness `session_id` (delivered on stdin) under
`.claude/livelog/<sid>.*`. A compaction in session S snapshots S's own log, never a
parallel agent's. The legacy shared `.claude/livelog_checkpoint.md` is still written for
backward-compatible tooling.

Safety net: if this session never ran /log (no per-session pointer), snapshot a TAIL of
the live transcript (`transcript_path` on stdin) instead, so the just-discussed context
(design decisions etc.) still survives the compaction.

INERT until registered in settings.local.json (see .claude/hooks/REGISTER_v2_hooks.md).
Any error -> exit 0 (never block a compaction)."""
import json, subprocess, sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent))
import _board

ROOT = _board.project_root()


def _read_stdin():
    try:
        if sys.stdin.isatty():
            return {}
        raw = sys.stdin.read()
        return json.loads(raw) if raw.strip() else {}
    except Exception:
        return {}


def _transcript_tail(path, max_chars=12000):
    """Best-effort: pull the human/assistant TEXT from the tail of a JSONL transcript,
    skipping huge tool_result blocks. Fail-soft to ''."""
    try:
        p = Path(path)
        if not path or not p.exists():
            return ""
        lines = p.read_text(encoding="utf-8", errors="replace").splitlines()
    except Exception:
        return ""
    out, total = [], 0
    for line in reversed(lines):
        line = line.strip()
        if not line:
            continue
        try:
            obj = json.loads(line)
        except Exception:
            continue
        msg = obj.get("message") or {}
        role = msg.get("role") or obj.get("type") or "?"
        content = msg.get("content")
        text = ""
        if isinstance(content, str):
            text = content
        elif isinstance(content, list):
            chunks = []
            for b in content:
                if isinstance(b, dict) and b.get("type") == "text" and b.get("text"):
                    chunks.append(str(b["text"]))
            text = "\n".join(chunks)
        if not text.strip():
            continue
        entry = "### %s\n%s\n" % (role, text)
        out.append(entry)
        total += len(entry)
        if total >= max_chars:
            break
    out.reverse()
    return "\n".join(out)[:max_chars]


try:
    hook = _read_stdin()
    sid = str(hook.get("session_id", "")).strip()
    tpath = str(hook.get("transcript_path", "")).strip()

    livelog = ROOT / ".claude" / "livelog"
    legacy_ptr = ROOT / ".claude" / "current_session_log.txt"
    legacy_chk = ROOT / ".claude" / "livelog_checkpoint.md"
    per_ptr = (livelog / ("%s.ptr" % sid)) if sid else None

    # Resolve THIS session's active log. With a session_id, use the PER-SESSION pointer
    # ONLY — never the shared legacy pointer (a parallel agent could own it; that is the
    # exact cross-contamination this fix removes). No sid (old single-agent harness) ->
    # legacy pointer for back-compat. No per-session log => transcript-tail fallback below.
    logp = None
    for cand in ([per_ptr] if sid else [legacy_ptr]):
        if cand and cand.exists():
            try:
                raw = cand.read_text(encoding="utf-8").strip()
            except Exception:
                raw = ""
            if raw:
                lp = Path(raw)
                if not lp.is_absolute():
                    lp = ROOT / lp
                if lp.exists():
                    logp = lp
                    break

    parts = ["# Live-log checkpoint (pre-compaction)\n"]
    if sid:
        parts.append("> session_id: %s\n" % sid)
    if logp is not None:
        parts.append("## Session log so far (%s)\n" % logp)
        parts.append(logp.read_text(encoding="utf-8", errors="replace"))
    else:
        # No /log was run for this session -> raw transcript tail as a fallback.
        tail = _transcript_tail(tpath)
        parts.append("## No /log for this session — raw transcript tail (fallback)\n")
        parts.append("> Run /log to replace this with a curated session log.\n\n")
        parts.append(tail or "_(transcript unavailable)_\n")

    # Auto board management before compaction: reconcile + MOVE cards (local git mv only).
    rec = _board.reconcile_path()
    if _board.board_exists() and rec.exists():
        out = subprocess.run([sys.executable, str(rec), "--apply"], capture_output=True,
                             text=True, timeout=20, cwd=str(_board.project_root()))
        parts.append("\n## Board reconcile (--apply)\n```\n" + (out.stdout or "")[-2000:] + "\n```")

    content = "\n".join(parts)
    # Per-session checkpoint (authoritative for this session) + legacy shared (back-compat).
    if sid:
        try:
            livelog.mkdir(parents=True, exist_ok=True)
            (livelog / ("%s.checkpoint.md" % sid)).write_text(content, encoding="utf-8")
        except Exception:
            pass
    legacy_chk.write_text(content, encoding="utf-8")
except Exception:
    pass
sys.exit(0)
