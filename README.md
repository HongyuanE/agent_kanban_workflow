# agent_kanban_workflow

A Claude Code plugin that gives any repository a **file-based Kanban board** and an **AI
session-continuity loop**. The board's folders *are* the state; markdown files are the cards;
a deterministic Python reconciler moves cards between lanes; and every session resumes cold
because the board + git history + session logs are the memory.

The plugin ships the logic; `/board-init` scaffolds an `agile-board/` into your repo that you
own and git-track.

## Install & start
1. Install the plugin (Claude Code marketplace / plugin install).
2. `cd` into your repo and run `/board-init` (namespaced: `/agent_kanban_workflow:board-init`).
3. Run `/orient` — first run asks for any project-specific docs + optional Jira config and
   records them in `agile-board/_meta/context.md`.
4. Daily loop: `/orient` to start → work → `/wrap` to close (reconcile + optional Jira mirror + commit).

## Commands (namespaced `/agent_kanban_workflow:<cmd>`)
- **`/board-init`** — scaffold the board into the current repo (idempotent).
- **`/orient`** — read-only start-of-session: reads NorthStar + Constitution, board overview, ranked "Do Next".
- **`/wrap`** — end-of-session: finalize the session log, reconcile the board, mirror to Jira, auto-commit (never push).
- **`/log`** — incremental, compaction-safe session log (writer half of the live-log loop).

## Automatic capture (no manual command)
Whenever a spec/design/plan is locked — this plugin's brainstorming, Superpowers, or native
Plan Mode — the **`board-append` skill** turns it into cards and presents them with Acceptance
Criteria for your sign-off (the guard against spec drift). Seam hooks (ExitPlanMode, new plan
files) and a remind-only Stop backstop make sure work doesn't escape the board.

## Board layout (scaffolded)
```
agile-board/
  00_NorthStar/   vision, pillars, priorities   (the ranking function)
  01_Constitution/ architectural laws
  02_Backlog/{high,medium,low}/  03_Planning/  04_InProgress/
  05_Review/  06_Blocked/  07_Done/<ISO-week>/  08_Cancelled/
  Epics/          status derived from ## Children
  session-logs/   agile-board/session-logs/<ISO-week>/
  _meta/context.md   onboarding-captured config (Jira key, extra reading)
  _scripts/       reconcile.py, jira_mirror.py (+ tests), jira_map.json
```

## Jira mirror (optional, one-way)
Markdown stays the source of truth. Set `JIRA_API_TOKEN` in your environment (never in a file);
provide `site`/`project` via `/orient` onboarding, `_scripts/.jira.key`, or `JIRA_*` env vars.
`/wrap` pushes automatically when configured.

## License
MIT — see [LICENSE](LICENSE).
