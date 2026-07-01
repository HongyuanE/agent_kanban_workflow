# agent_kanban_workflow

> A Claude Code plugin that turns any repository into a **file-based Kanban board** with an **AI session-continuity loop** — so your agent plans on a board, never loses context between sessions, and no work ever escapes tracking.

[![version](https://img.shields.io/badge/version-1.0.0-blue)](https://github.com/HongyuanE/agent_kanban_workflow/releases)
[![license](https://img.shields.io/badge/license-MIT-green)](LICENSE)
[![Claude Code plugin](https://img.shields.io/badge/Claude%20Code-plugin-8A63D2)](https://docs.claude.com/en/docs/claude-code)
[![tests](https://img.shields.io/badge/tests-43%20passing-brightgreen)](#testing)

---

## Why

Working with an AI coding agent across many sessions has two chronic failure modes:

1. **Context evaporates.** Close the session (or hit a compaction) and the *why* behind decisions is gone — you re-explain the same things next time.
2. **Work escapes tracking.** You brainstorm a plan, the agent starts coding, and nothing on any board reflects what's actually happening. Scope drifts silently.

`agent_kanban_workflow` fixes both with **plain files in your repo** — no database, no SaaS, no lock-in:

- The **board is folders**: a card's lane *is* the directory it lives in. Git is the history.
- A deterministic Python **reconciler** moves cards between lanes from their Acceptance-Criteria checkboxes — no LLM guesswork in the state machine.
- Every session **resumes cold** from the board + git log + session logs.
- Whenever a plan is locked (this plugin, Superpowers, or native Plan Mode), the agent **automatically proposes cards for your sign-off** — the guard against scope drift.

## How it works

```
                 /orient  ──►  read NorthStar + Constitution + last session's Carryover
   (cold start)               run reconciler (report) ──► ranked "Do Next"
        │
        ▼
   you + agent work ──►  plan locked?  ──► board-append skill proposes cards ──► you sign off
        │                                   (ACs are the drift guard)
        ▼
                 /wrap   ──►  finalize session log ──► reconcile (--apply, git mv)
   (session end)              ──► optional Jira mirror ──► auto-commit (never push)
```

The board's folder state, the git history, and the session logs *are* the memory. Nothing depends on the model remembering.

## Install

Requires [Claude Code](https://docs.claude.com/en/docs/claude-code) and Python 3.10+.

```bash
# Add the plugin (from the marketplace, or a local clone):
/plugin marketplace add HongyuanE/agent_kanban_workflow
/plugin install agent_kanban_workflow
```

Then, in any git repo:

```bash
/board-init          # scaffolds agile-board/ into your repo (idempotent)
/orient              # first run asks for extra docs + optional Jira config
```

New to it? Follow the **[5-minute tutorial »](docs/TUTORIAL.md)**

## Commands

Plugin commands are namespaced (`/agent_kanban_workflow:<cmd>`; the bare form works when unambiguous).

| Command | What it does |
|---|---|
| `/board-init` | Scaffold the `agile-board/` into the current repo. Idempotent. |
| `/orient` | **Read-only** start-of-session: reads NorthStar + Constitution, gives a board overview, and a ranked "Do Next". Never mutates the board. |
| `/wrap` | End-of-session: finalize the session log, reconcile the board, mirror to Jira (if configured), auto-commit. **Never pushes.** |
| `/log` | Incremental, compaction-safe session log (the writer half of the live-log loop). |

Plus the model-invoked **`board-append`** skill (no command — it fires on its own when a design is locked).

## The board

`/board-init` scaffolds this into your repo (you own it, git-tracks it):

```
agile-board/
  00_NorthStar/     vision · pillars · priorities     ← the ranking function
  01_Constitution/  architectural laws no card may violate
  02_Backlog/{high,medium,low}/
  03_Planning/  04_InProgress/  05_Review/  06_Blocked/
  07_Done/<ISO-week>/   08_Cancelled/
  Epics/            status derived from a ## Children checklist
  session-logs/<ISO-week>/
  _meta/context.md  onboarding-captured config (Jira key, extra reading)
  _scripts/         reconcile.py · jira_mirror.py (+ tests) · jira_map.json
```

**Cards** are markdown files (`S###-title.md`, `E##-title.md`). Each has `## Acceptance Criteria`
checkboxes; the reconciler routes by them: all ACs ticked → `07_Done/<week>/`; only
`(HUMAN REVIEW)` left → `05_Review/`; `## Blocked By` present → `06_Blocked/`.

## The capture guarantee

The board is only useful if it reflects *all* work. Whenever a spec/design/plan is locked —
this plugin's brainstorming, Superpowers, or native Plan Mode — the **`board-append` skill**
turns it into cards and presents them with Acceptance Criteria for your sign-off. Two seam
hooks (on `ExitPlanMode` and on new plan files) fire it early; a remind-only `Stop` backstop
catches raw coding that skipped planning. Nothing hard-blocks — it reminds, you decide.

## Jira mirror (optional, one-way)

Markdown stays the source of truth; Jira is a downstream projection (never read back). Config
precedence: **env > `_scripts/.jira.key` (gitignored) > `_meta/context.md`**. The API token is
**env-only** (`JIRA_API_TOKEN`) and never stored in a file.

```bash
export JIRA_API_TOKEN=...            # never in a file
python agile-board/_scripts/jira_mirror.py --dry-run   # preview, no network
```

`/wrap` runs `--push` automatically when Jira is configured. See [the board README](templates/board-skeleton/README.md#jira-mirror-optional).

## Testing

Pure-stdlib Python; 43 unit tests, no network:

```bash
python -m unittest discover -s templates/board-skeleton/_scripts -p 'test_*.py'   # reconciler + Jira mirror
python -m unittest discover -s hooks -p 'test_*.py'                               # board locator + id helper
```

## Project structure

```
.claude-plugin/plugin.json   plugin manifest
commands/                    /board-init /orient /wrap /log
skills/board-append/         model-invoked card-capture skill
hooks/                       hooks.json + Python hooks (livelog, autoboard, capture) + _board locator
templates/board-skeleton/    the board copied into your repo by /board-init
```

Hooks locate the *user's* board via `CLAUDE_PROJECT_DIR` → `agile-board/` (never via the plugin's own path).

## Roadmap

- [ ] Overnight autonomous runs (unattended backlog execution)
- [ ] Two-way / richer Jira sync
- [ ] Config-file path overrides beyond conventions

## Contributing

See [CONTRIBUTING.md](CONTRIBUTING.md). Issues and PRs welcome.

## License

MIT © Hongyuan — see [LICENSE](LICENSE).
