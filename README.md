# agent_kanban_workflow

A Claude Code plugin that gives any repository a file-based Kanban board and an
AI session-continuity loop. The plugin ships the logic; `/board-init` scaffolds a
board into your repo that you own and git-track.

## Quick start
1. Install the plugin.
2. `cd` into your repo and run `/board-init` (namespaced: `/agent_kanban_workflow:board-init`).
3. Run `/orient` to get a board overview and pick work. (Continuity loop ships in Plan 2.)

## Status
v0.1 (Foundation): plugin skeleton, `/board-init`, deterministic reconciler.
