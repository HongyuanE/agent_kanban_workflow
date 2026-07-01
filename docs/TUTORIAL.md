# Tutorial — from empty repo to tracked work in 5 minutes

This walks through the full loop: scaffold a board, orient, capture a plan into cards, do the
work, and wrap. Commands are shown in their namespaced form; the bare `/board-init` etc. also
works when unambiguous.

## 0. Prerequisites
- [Claude Code](https://docs.claude.com/en/docs/claude-code) with the `agent_kanban_workflow`
  plugin installed.
- A git repository (`git init` if you don't have one — the board lives in git).
- Python 3.10+ on your PATH (the reconciler and hooks are pure-stdlib Python).

## 1. Scaffold the board

```
/board-init
```

This copies `agile-board/` into your repo — the lanes, `00_NorthStar/`, `01_Constitution/`,
`_meta/context.md`, and the vendored `_scripts/reconcile.py`. It verifies by running the
reconciler on the fresh board (`Board clean — zero drift.`). Review and commit it yourself —
`/board-init` never commits for you.

Fill in the two docs that anchor everything:
- `agile-board/00_NorthStar/` — your vision, 3–5 pillars, and current-phase priorities. This is
  the **ranking function**: work that serves a pillar beats work that doesn't.
- `agile-board/01_Constitution/rules.md` — architectural laws no card may violate.

## 2. Orient

```
/orient
```

On the **first run** it asks two questions and records the answers in `agile-board/_meta/context.md`:
1. Any project-specific docs to always read during orientation (architecture map, API ref, …)?
2. Do you want Jira mirroring? If so, the project key + base URL (the API token goes in the
   `JIRA_API_TOKEN` env var — never pasted).

Then it produces an **Orientation Report**: where you are, carryover from last session, WIP
status, architecture guardrails, and a ranked **Do Next**. It is strictly read-only — it never
moves or creates cards.

## 3. Plan something — and watch it become cards

Plan a feature however you like: this plugin's brainstorming, the Superpowers workflow, or
Claude Code's native Plan Mode. **When the plan is locked**, the `board-append` skill kicks in
automatically. It:
1. judges the scale (a single **Story**, or an **Epic** + child stories),
2. drafts the cards with `## Acceptance Criteria`, and
3. **shows them to you for sign-off** before writing anything.

That sign-off is the point — you approve the ACs, which is what keeps scope from drifting. On
approval the cards land in `agile-board/02_Backlog/` (or `03_Planning/` if work is imminent).

> You never type a command for this. If you start coding without a plan, a gentle `Stop`-hook
> reminder nudges you to capture the work before the session ends.

## 4. Do the work

Move a card to `agile-board/04_InProgress/` and implement. As you satisfy each Acceptance
Criterion, tick its checkbox (`- [x]`) and add a note under `## Verification Log`. Mark
human-only checks `(HUMAN REVIEW)` or `(HUMAN ACTION)` so the reconciler routes correctly.

## 5. Wrap

```
/wrap
```

This:
1. finalizes the session log at `agile-board/session-logs/<ISO-week>/` — the **Carryover**
   section is the contract the next `/orient` reads;
2. runs `reconcile.py --apply` — cards with all ACs ticked `git mv` to `07_Done/<week>/`, epics
   sync their child-ticks, `index.md` regenerates;
3. mirrors to Jira if configured (one-way);
4. auto-commits (staged by name) — **never pushes**; and
5. prints a copy-pasteable session name.

## 6. Next session

Run `/orient` again. It reads your last **Carryover**, shows the reconciled board, and hands you
a ranked Do Next — cold-start with zero re-explanation.

---

## The reconciler, directly

The board's state machine is deterministic and testable — you can drive it yourself:

```bash
python agile-board/_scripts/reconcile.py            # report drift (read-only)
python agile-board/_scripts/reconcile.py --apply    # move cards + regenerate index.md
```

## Troubleshooting

- **Hooks don't seem to fire** — they no-op silently unless `agile-board/` exists in the repo
  you're working in. Run `/board-init` first.
- **`/wrap` Jira step is skipped** — Jira is optional; it runs only when `jira_mirror.py` exists
  and `JIRA_API_TOKEN` + a project key are configured. The local board stays authoritative.
- **A backlog card in `high/medium/low` looks stuck** — that's expected; the reconciler never
  auto-moves human-selected backlog cards, it only flags drift.
