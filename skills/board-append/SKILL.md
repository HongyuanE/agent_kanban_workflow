---
name: board-append
description: Use immediately after any spec, design, or implementation plan is locked/approved — including plans from Superpowers or native Plan Mode — to transfer the locked work into Kanban cards on the agile-board and get the user's sign-off. Also use when implementation has begun with no card tracking it.
---

# board-append — locked design → board cards (with sign-off)

Your standing job: **no work escapes the board.** When a spec/design/plan is locked, turn it
into cards on `agile-board/` and get the user to sign off on the Acceptance Criteria. The user
does not need to know how you split the work — they DO need to approve the cards + ACs, because
that sign-off is the guard against spec drift.

## When this runs
- A brainstorming/spec was just approved, OR
- A plan file was just written under `docs/superpowers/plans/`, OR
- Native Plan Mode was just exited with an approved plan, OR
- Code changes have started with no `agile-board/04_InProgress/` card tracking them.

If `agile-board/` does not exist, say so and suggest `/board-init` — do not create cards elsewhere.

## Procedure
1. **Read the locked design.** Prefer the written artifact (the approved spec/plan). If none
   exists (raw coding), reconstruct scope from `git diff` + the conversation.
2. **Judge scale and split — this is your call, not the user's:**
   - Large / multi-subsystem / multi-phase → one **Epic** card in `agile-board/Epics/`
     (`E##-title.md` with a `## Children` checklist) + child Story cards (`E##-#-title.md`).
   - Small / single change → **one Story card** (`S###-title.md`).
3. **Assign IDs (separate counters).** Story IDs = highest `S###` across ALL board folders + 1.
   Epic IDs = highest `E##` across ALL board folders + 1. The plugin ships `hooks/_nextid.py`
   (`next_story_id`, `next_epic_id`) — or scan the tree yourself.
4. **Draft each card** with: a `# S### — title` header, a `## Acceptance Criteria` checklist
   (`- [ ]` items, each testable; tag human-only checks `(HUMAN REVIEW)` / `(HUMAN ACTION)`), a
   `## Verification Log` stub, and `## Blocked By` only if real.
5. **Present the cards + ACs for sign-off.** Show the proposed card set — IDs, titles, and full
   ACs — and ask the user to confirm or adjust. Do NOT write files yet.
6. **On sign-off, write the cards** into `agile-board/02_Backlog/<priority>/` (or `03_Planning/`
   if work is imminent). For an epic, also write the epic card into `Epics/`.
7. Confirm what landed and where. Do not reconcile or commit — `/wrap` (or the autoboard hook)
   handles board sync.

## Guardrails
- The human is the author of record: never write cards before sign-off.
- One Acceptance Criterion = one verifiable outcome. Avoid vague ACs ("works well").
- Keep card scope aligned to the locked design; if you discover scope beyond it, propose it as a
  separate card, don't silently fold it in.
