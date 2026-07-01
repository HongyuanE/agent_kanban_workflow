# Contributing

Thanks for your interest! This plugin is intentionally small, dependency-free, and
convention-driven. Please keep it that way.

## Principles
- **Pure stdlib.** The reconciler, Jira mirror, and hooks use only the Python standard library.
  No third-party runtime dependencies.
- **The board is files.** State lives in folders and markdown, versioned by git. No database.
- **Determinism over cleverness.** The lane state machine (`reconcile.py`) must be predictable
  and fully unit-tested — no LLM in the routing logic.
- **Markdown is the source of truth.** Any external sync (e.g. Jira) is one-way and downstream.

## Development setup
```bash
git clone https://github.com/HongyuanE/agent_kanban_workflow
cd agent_kanban_workflow
python -m unittest discover -s templates/board-skeleton/_scripts -p 'test_*.py'
python -m unittest discover -s hooks -p 'test_*.py'
```
Requires Python 3.10+ and git. No install step.

## Layout
- `commands/` — user-invoked slash commands (markdown prompts).
- `skills/board-append/` — the model-invoked capture skill.
- `hooks/` — `hooks.json` + Python hooks; `_board.py` resolves the user board via
  `CLAUDE_PROJECT_DIR` (never `__file__`).
- `templates/board-skeleton/` — the board copied into a user repo by `/board-init`; its
  `_scripts/` holds the vendored, tested `reconcile.py` and `jira_mirror.py`.

## Tests
Every change to `reconcile.py`, `jira_mirror.py`, or a Python hook needs a test. Prefer
`unittest` with `tempfile` fixtures (see the existing suites). Network-touching paths must have
a credential-free `--dry-run` and offline tests.

## Pull requests
- Keep PRs focused; one concern each.
- Run both test suites before opening.
- Update the README / tutorial if behavior or commands change.
- Don't add runtime dependencies without discussion.
