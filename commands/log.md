---
description: Incremental, compaction-safe session log — maintain one durable log file for the whole session.
argument-hint: "[optional note / focus for this update]"
---

# /log — Incremental session log (compaction-safe)

Maintain **one durable session-log file for the whole session**, updated as work proceeds, so a
compaction (or crash) can never erase early-session detail. This is the *writer* half of the
live-log loop; the plugin hooks do the rest:
- `livelog_precompact.py` (PreCompact) snapshots this session's log to a per-session checkpoint.
- `session_boot.py` (SessionStart) re-injects that checkpoint after a compact and stamps the id.

`/log` is incremental and idempotent-ish — call it any time (after a milestone, before an
expected compaction, whenever). It never ends the session. `/wrap` finalizes the *same* file.

Optional arg `<note>`: a short focus/title for this update.

## What to capture — the detail bar
Record enough that a fresh post-compact session needs no re-explanation:
- **Design decisions & rationale** — highest value; never compress away. What was decided, why,
  alternatives rejected, constraints. Quote the user's framing where it matters.
- User instructions & preferences stated this session.
- Commits (hashes), files touched, test/verification results.
- Live **Carryover** (what's next) and **Uncommitted** (pending work).

## Step 1 — Resolve this session's log file (per-session; multi-agent safe)
1. Resolve `<sid>`: prefer the `session_id:` from the injected `## Live-log session` block (it is
   *your* session, race-free). Fallback: `.claude/current_session_id.txt`. If both missing, use
   `bootstrap-<YYYYMMDD-HHMM>`.
2. Read the per-session pointer `.claude/livelog/<sid>.ptr`.
3. **APPEND** if that pointer exists, its file exists, and the file's `Session-ID:` equals `<sid>`;
   otherwise **CREATE**.

## Step 2a — CREATE (first /log of the session)
- Path: `agile-board/session-logs/<YYYY-Www>/Session_Log_YYYY-MM-DD.md` (create the week folder if
  missing; use `_Part2`, `_Part3`, … if today's exists — never overwrite another session's log).
- Header:
  ```
  # Session Log - YYYY-MM-DD [(Part N)]
  Date: YYYY-MM-DD
  Session-ID: <sid>
  Status: LIVE (incremental — maintained by /log; finalized by /wrap)
  ```
- Write a first `## Session Summary` + standing sections (Design decisions / Board / Code /
  Carryover), mirroring the `/wrap` shape so `/wrap` can finalize it in place.
- End with `## /log incremental updates` (the append target).
- Write the per-session pointer `.claude/livelog/<sid>.ptr` (create `.claude/livelog/` if missing);
  mirror into `.claude/current_session_log.txt` for back-compat.

## Step 2b — APPEND (subsequent /log calls)
Under `## /log incremental updates`, append a tight block:
```
### <HH:MM> — <note or short title>
- <what changed since last update: commits, files, decisions, results, new carryover>
```
Update the live Carryover / Uncommitted sections in place if they changed. Keep it concise.

## Step 3 — Confirm
One line: created vs appended, the file path, and optionally run
`python "${CLAUDE_PLUGIN_ROOT}/hooks/livelog_precompact.py"` to refresh the checkpoint immediately.

## Rules
- **One file per session.** The `Session-ID` + per-session pointer guarantee every `/log` and the
  final `/wrap` write to the same file, and that parallel agents never share a pointer.
- Do NOT reconcile the board, mirror Jira, or commit here — that's `/wrap`. `/log` only writes the
  narrative log + pointer.
- Fail-soft: if ambiguous, prefer appending to the pointed file over creating duplicates.
