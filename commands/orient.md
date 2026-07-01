---
description: Start-of-session context rebuild + ranked task recommendation from the Kanban board. Read-only — never moves or creates cards.
argument-hint: "[optional focus, e.g. a topic or a card ID like S036]"
---

# /orient — Context Retrieval + Task Recommendation

Rebuild project context from a cold start (the user may have paused for days) and
**recommend** what to work on next. **Strictly read-only: never `git mv` a card, never
create or edit a card, never change any file except — on first run only — recording the
onboarding answers into `agile-board/_meta/context.md`.**

Optional focus `$ARGUMENTS`: bias prioritization toward that topic or card. If empty,
prioritize across the whole board.

Work the steps in order. Read silently; do not dump file contents. The single deliverable
is the **Orientation Report** in Step 5.

## Step 1 — The "why" and the "law"
- Read `agile-board/00_NorthStar/` (vision, pillars, priorities). This is the ranking
  function — work that serves a pillar beats work that doesn't. `priorities.md` also carries
  the macro/roadmap "where are we in the arc" context.
- Skim `agile-board/01_Constitution/` for the architectural constraints that bound any work
  you recommend.

## Step 2 — First-run onboarding (once) / extra reading
Read `agile-board/_meta/context.md`.
- **If it is unpopulated** (still shows `_none recorded yet` / `_none_`), ask the user ONCE:
  1. "Are there project-specific docs I should always read during orientation (architecture
     map, roadmap, API reference)? Give paths, or say none."
  2. "Do you want Jira mirroring? If so, what's the Jira project key and base URL? (Set the
     API token in the `JIRA_API_TOKEN` env var — never paste it here.)"
  Then **write the answers into `agile-board/_meta/context.md`** in this exact parseable form
  (the Jira mirror reads these keys):
  - under `## Extra reading`: one `- <path>` bullet per doc (or `_none_`).
  - under `## Jira`: `- project key: <KEY>` and `- base url: <URL>` (or leave `_none_`).
  This is the only file `/orient` ever writes.
- **If it is populated:** read each doc listed under `## Extra reading` before proceeding.

## Step 3 — Recent history
Find the latest ISO-week folder in `agile-board/session-logs/` and read the 2 most recent
session logs. Focus on `## Carryover (next-session items)` — that is the contract `/wrap`
left for you. Convert relative dates to absolute.

## Step 4 — Live board state (mechanical, not from memory)
- Run the reconciler in report mode: `python agile-board/_scripts/reconcile.py` (read-only;
  lists cards that should move, epics ready to complete, ghost children). Fold its drift
  summary into your report.
- List `03_Planning/`, `04_InProgress/`, `05_Review/`, `06_Blocked/`. For each Blocked card
  note its `## Blocked By` — a blocker that just cleared is often the highest-leverage next
  action. Skim `02_Backlog/{high,medium,low}/`. Epics live in `Epics/` (status derived from
  `## Children`). WIP cap: InProgress ≤ 2–3 (epics don't count); Planning small.
- Derive file/change state from the repo itself (`git status`, `git log --oneline -5`), not
  from prose. Verify before you trust.

## Step 5 — Orientation Report (concise)
Output exactly:
1. **Where we are** — phase (from priorities) + a 2–3 line synthesis of the last session.
2. **Carryover** — unresolved blockers / pending decisions, each with the file or card it touches.
3. **WIP status** — what's in InProgress / Review / Planning, and whether the WIP cap leaves
   room to start something new (if not, finishing/unblocking WIP IS the recommendation).
4. **Architecture guardrails** — the Constitution rules any likely next work must respect.
5. **Do Next (ranked top 3)** — each: `S### — title`, **why now** (which pillar +
   dependency/blocker linkage), rough size, one-line sketch of the work.

## Step 6 — Stop and wait
`/orient` ends at the report. Do NOT move, create, or edit any card. Card creation happens
via the board-append skill (with your sign-off) when a design is locked, or when the user
explicitly asks — never as part of `/orient`.

## Guardrails
- Read-only except the one-time `_meta/context.md` onboarding write.
- New problems you notice are **reported as candidate cards** (with suggested priority and the
  next free ID = highest `S###` + 1), described in the reply — not created.
