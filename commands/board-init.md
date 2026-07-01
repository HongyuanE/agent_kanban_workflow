---
description: Scaffold a file-based Kanban board (agile-board/) into this repo. Idempotent.
---

# /board-init — Scaffold the board

Set up `agent_kanban_workflow` in the current repository. **Idempotent:** never
overwrite existing board content; only create what is missing.

## Step 1 — Preconditions
- Confirm the current directory is a git repository (`git rev-parse --show-toplevel`).
  If not, tell the user and offer to run `git init`. Do not proceed without a repo.
- If `agile-board/` already exists, do NOT clobber it. Report what is present and skip
  to Step 3 (verify).

## Step 2 — Scaffold
- Copy the plugin's `templates/board-skeleton/` into `<repo-root>/agile-board/`,
  preserving structure (lanes, `00_NorthStar/`, `01_Constitution/`, `_meta/context.md`,
  `_scripts/reconcile.py`, `_scripts/test_reconcile.py`, `index.md`, `README.md`,
  `.gitignore`).
- Keep `.gitkeep` files so empty lanes are tracked.

## Step 3 — Verify (gate on reconcile-clean, not on the unit tests)
- Run `python agile-board/_scripts/reconcile.py`. Expected on a fresh board:
  `Board clean — zero drift.` and a regenerated `agile-board/index.md`. **This is the
  success gate.**
- Optionally, if `git` and Python are available, run the reconciler's own test suite as a
  smoke check: `cd agile-board/_scripts && python -m unittest test_reconcile`. Git-dependent
  tests self-skip when `git` is absent; a skip is not a failure. Do NOT block init on this.

## Step 4 — Report
Tell the user:
- where the board was created,
- to fill in `00_NorthStar/` and `01_Constitution/`,
- that `/orient` and `/wrap` drive the daily loop,
- that the agent will automatically propose cards (board-append) whenever a design is locked.

## Guardrails
- Never overwrite an existing card, NorthStar doc, or Constitution the user has edited.
- Do not commit on the user's behalf here — scaffolding is theirs to review and commit.
