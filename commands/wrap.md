---
description: End-of-session logging — write the session log, reconcile the board, mirror to Jira, and auto-commit (never push).
argument-hint: "[optional note, e.g. 'partial session']"
---

# /wrap — Activity Logging & Board Close-out

Close the work session so a future `/orient` can resume cold without losing progress. Follow
the steps in order; pause and self-check between them. Optional emphasis: `$ARGUMENTS`.

## Step 0 — Ground truth (mechanical, not from memory)
Run and read the output yourself:
- `git status`
- `git diff --stat` and `git log --oneline -5`

The changelog and "what changed" come from this, not from your recollection.

## Step 1 — Finalize the session log
The log is built live by `/log` at the path in this session's pointer
`.claude/livelog/<sid>.ptr` (resolve `<sid>` from the injected `## Live-log session` block;
fall back to `.claude/current_session_log.txt`). `/wrap` **finalizes** it — it does not
reconstruct from memory. If no live log exists yet, create it now from Step 0's git truth.

- Path: `agile-board/session-logs/<YYYY-Www>/Session_Log_YYYY-MM-DD.md` (create the week folder
  if missing; use `_Part2`, `_Part3` if one exists for today). Logs are written in English.
- Required sections:
  - Header: `# Session Log - YYYY-MM-DD`, date, and `## Timezone:` (use the project's timezone;
    ask once and record it in `_meta/context.md` if unknown).
  - `## Session summary` — what this session accomplished, big-picture.
  - Per-task detail (Problem / What I did / Files changed / Root cause / Fix / Verification / Commit).
  - `## Carryover (next-session items)` — **the most important section**; the contract `/orient`
    reads next. List unresolved blockers, pending decisions, unfinished logic, handoffs. Be
    specific (file paths, card IDs).
  - `## Commit` — hash(es) + message (fill after Step 4).
  - `## File changelog` — file change table, sourced from Step 0.
- Capture architectural decisions + rationale, not just what changed.

## Step 2 — Reconcile the board
Run the deterministic reconciler (source of truth, not eyeballing):
```
python agile-board/_scripts/reconcile.py --apply
```
It auto-moves cards by AC state (all ACs ticked & none `(HUMAN REVIEW)` → `07_Done/<week>/`;
only `(HUMAN REVIEW)` left → `05_Review/`; `## Blocked By` present → `06_Blocked/`), syncs epic
child-ticks, and regenerates `index.md`. Before running it, tick the ACs you completed and write
each card's `## Verification Log` so routing is correct. Report what moved (its `APPLIED:` lines).
Then remove `agile-board/_meta/.capture_reminded` if it exists (resets the capture reminder).
Surface new issues discovered this session as proposed **new Backlog cards** (ID = highest
`S###` + 1); don't fold them into existing cards.

## Step 3 — Mirror to Jira
If `agile-board/_scripts/jira_mirror.py` exists AND Jira is configured (a `## Jira` project key
in `_meta/context.md` or a `.jira.key`, plus the `JIRA_API_TOKEN` env var), mirror the reconciled
board one-way (Markdown stays source of truth):
```
python agile-board/_scripts/jira_mirror.py --push
```
Commit `agile-board/_scripts/jira_map.json` if it changed. If the script is absent or Jira is
unreachable/unconfigured, note it and continue — the local board is authoritative.

## Step 4 — Commit (auto; no confirmation)
1. From Step 0's git output, draft a commit message covering scripts/docs/data/cleanup changes.
   Match the repo's commit style.
2. Stage specific files by name and commit. Avoid blanket `git add -A`; never stage secrets
   (`.jira.key`), build caches, or large binaries. Include the session log + Step 2 board moves.
3. Write the hash back into the log's `## Commit` and `## File changelog`.
4. **Never `git push` unless the user explicitly asks** — pushing is shared/irreversible.
5. Report: commit hash, files changed, push status (not pushed unless asked).

## Step 5 — Name the session
End with a copy-pasteable session name in its own code block as the last line:
```
YYYY-MM-DD *What we did in 3–5 words*
```

## Guardrails
- The log is the long-term memory; if a beat can't be summarized faithfully, record it as an
  explicit `## Carryover` item rather than compressing away the fidelity.
- This is the write/record half of the loop; `/orient` is the read/plan half. Whatever you put
  in `## Carryover` is what the next session resumes from.
