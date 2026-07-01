#!/usr/bin/env python3
"""Deterministic Kanban board reconciler. Source of truth = the folder.
Pure stdlib. Part of the agent_kanban_workflow plugin; vendored into <repo>/agile-board/_scripts/."""
from __future__ import annotations
import argparse, re, shutil, subprocess, sys
from dataclasses import dataclass, field
from datetime import date
from pathlib import Path

BOARD = Path(__file__).resolve().parent.parent            # .../AI_Agile
EPICS_DIR = "Epics"
STATE_LANES = ["02_Backlog", "03_Planning", "04_InProgress", "05_Review",
               "06_Blocked", "07_Done", "08_Cancelled"]
ACTIVE_LANES = {"04_InProgress", "05_Review", "06_Blocked"}   # reconciler may relane these
HUMAN_ACTION = "(HUMAN ACTION)"
HUMAN_REVIEW = "(HUMAN REVIEW)"
AC_RE = re.compile(r'^\s*- \[([ xX])\]\s*(.*\S)\s*$')
ID_RE = re.compile(r'\b(E\d+(?:-\d+)?|S\d+)\b')
PLACEHOLDER_VL = re.compile(r'<\s*empty', re.I)
WEEK_RE = re.compile(r'\d{4}-W\d{2}$')                     # ISO-week archive subfolder


@dataclass
class AC:
    text: str
    checked: bool
    human_action: bool
    human_review: bool


@dataclass
class Card:
    id: str
    path: Path
    lane: str                       # current folder, e.g. "04_InProgress" or "Epics"
    is_epic: bool
    acs: list[AC] = field(default_factory=list)
    blocked_by: bool = False
    has_vl: bool = False
    children: list[tuple[str, bool]] = field(default_factory=list)  # (id, checked) epics only
    title: str = ""
    archived: bool = False          # lives in a week-subfolder (e.g. 05_Review/2026-W22) — frozen


def _sections(text: str) -> dict[str, str]:
    """Map '## Heading' -> body text up to the next '## '."""
    out, cur, buf = {}, None, []
    for line in text.splitlines():
        if line.startswith("## "):
            if cur is not None:
                out[cur] = "\n".join(buf)
            cur, buf = line[3:].strip().lower(), []
        elif cur is not None:
            buf.append(line)
    if cur is not None:
        out[cur] = "\n".join(buf)
    return out


def _section(secs: dict[str, str], *prefixes: str) -> str:
    """First section whose (lowercased) heading STARTS WITH any prefix — tolerant of
    heading variants like 'Acceptance Criteria (sketch)' or 'Verification Log (AC1)'."""
    for k, v in secs.items():
        if any(k.startswith(p) for p in prefixes):
            return v
    return ""


def parse_acs(body: str) -> list[AC]:
    acs = []
    for line in body.splitlines():
        m = AC_RE.match(line)
        if not m:
            continue
        checked = m.group(1).lower() == "x"
        txt = m.group(2)
        acs.append(AC(txt, checked, HUMAN_ACTION in txt, HUMAN_REVIEW in txt))
    return acs


def parse_children(body: str) -> list[tuple[str, bool]]:
    kids = []
    for line in body.splitlines():
        m = AC_RE.match(line)
        if not m:
            continue
        idm = ID_RE.search(m.group(2))
        if idm:
            kids.append((idm.group(1), m.group(1).lower() == "x"))
    return kids


def _first_title(text: str, fallback: str) -> str:
    for line in text.splitlines():
        if line.startswith("# "):
            head = line[2:].strip()
            # "S161 — title" -> "title"; keep whole if no dash
            return head.split("—", 1)[-1].strip() if "—" in head else head
    return fallback


def parse_card(path: Path, lane: str) -> Card:
    text = path.read_text(encoding="utf-8", errors="replace")
    idm = ID_RE.search(path.name)
    cid = idm.group(1) if idm else path.stem
    is_epic = bool(re.fullmatch(r"E\d+", cid))   # E04 = epic; E08-1 = epic CHILD story, not epic
    secs = _sections(text)
    blocked = bool(_section(secs, "blocked by").strip())
    vl = _section(secs, "verification log")
    has_vl = bool(vl.strip()) and not PLACEHOLDER_VL.search(vl)
    acs = parse_acs(_section(secs, "acceptance criteria"))
    kids = parse_children(_section(secs, "children")) if is_epic else []
    return Card(cid, path, lane, is_epic, acs, blocked, has_vl, kids,
                title=_first_title(text, cid))


def derive_lane(card: Card) -> str | None:
    """Target STATE lane for a story card, or None to leave it alone
    (epics, or cards with no ACs to judge by)."""
    if card.is_epic:
        return None
    if card.blocked_by:
        return "06_Blocked"
    if not card.acs:
        return None
    if all(a.checked for a in card.acs):
        return "07_Done"
    unchecked = [a for a in card.acs if not a.checked]
    # Review only when human-review is the ONLY work left AND there's evidence the agent already
    # did its part (a ticked AC or a Verification Log). Tagging an AC "(HUMAN REVIEW)" does NOT
    # make a not-started card ready for review — such a card stays InProgress.
    if all(a.human_review for a in unchecked) and (any(a.checked for a in card.acs) or card.has_vl):
        return "05_Review"
    return "04_InProgress"


def inprogress_label(card: Card) -> str:
    """For a card the rules keep in InProgress: who holds the ball."""
    non_review_unchecked = [a for a in card.acs if not a.checked and not a.human_review]
    if non_review_unchecked and all(a.human_action for a in non_review_unchecked):
        return "awaiting human action"
    return "agent-continuable"


def planned_move(card: Card) -> str | None:
    """Lane to MOVE this card to, or None to leave it. Encodes per-lane safety:
    - epics / archived (week-subfolder) cards never move;
    - InProgress/Review flow forward by AC completion;
    - Blocked only auto-advances to Done (all ACs checked); a blocker clearing
      is a human signal, so never auto-pull Blocked -> InProgress;
    - Backlog/Planning are human-selected; never auto-moved (only flagged)."""
    if card.is_epic or card.archived:
        return None
    target = derive_lane(card)
    if not target:
        return None
    if card.lane in ("04_InProgress", "05_Review"):
        return target if target != card.lane else None
    if card.lane == "06_Blocked":
        return "07_Done" if target == "07_Done" else None
    return None


def scan_board(root: Path) -> list[Card]:
    cards = []
    for lane in STATE_LANES:
        d = root / lane
        if not d.is_dir():
            continue
        for p in d.rglob("*.md"):
            if p.name.lower() == "readme.md" or p.name.startswith("_"):
                continue
            c = parse_card(p, lane)
            c.archived = bool(WEEK_RE.match(p.parent.name))   # only ISO-week subfolders => frozen archive
            cards.append(c)
    edir = root / EPICS_DIR
    if edir.is_dir():
        for p in edir.glob("*.md"):
            if p.name.lower() == "readme.md" or p.name.startswith("_"):
                continue
            cards.append(parse_card(p, EPICS_DIR))
    return cards


def build_report(cards: list[Card]) -> list[dict]:
    by_id = {c.id: c for c in cards}
    rep: list[dict] = []
    for c in cards:
        if c.is_epic and c.lane != EPICS_DIR:
            continue   # archived/old epics (Done/Cancelled) are frozen — not tracked
        if c.is_epic:
            for kid_id, kid_checked in c.children:
                if kid_id not in by_id:
                    rep.append({"kind": "ghost_child", "id": c.id, "child": kid_id})
                else:
                    actually_done = by_id[kid_id].lane in ("07_Done", "08_Cancelled")
                    if actually_done != kid_checked:
                        rep.append({"kind": "child_tick", "id": c.id, "child": kid_id,
                                    "done": actually_done})
            if c.children and all(
                by_id.get(k) and by_id[k].lane in ("07_Done", "08_Cancelled")
                for k, _ in c.children):
                rep.append({"kind": "epic_complete", "id": c.id})
            continue
        if c.archived:
            continue
        mv = planned_move(c)
        if mv:
            rep.append({"kind": "move", "id": c.id, "from": c.lane, "to": mv,
                        "path": str(c.path)})
        elif c.lane in ("02_Backlog", "03_Planning"):
            t = derive_lane(c)
            if t in ("05_Review", "07_Done"):
                rep.append({"kind": "flag", "id": c.id,
                            "note": f"looks {t} but sits in {c.lane}", "path": str(c.path)})
        if c.lane == "05_Review" and not any(a.human_review for a in c.acs) and c.has_vl:
            rep.append({"kind": "flag", "id": c.id,
                        "note": "in Review with no (HUMAN REVIEW) AC — likely auto-closable"})
    return rep


def iso_week_folder() -> str:
    y, w, _ = date.today().isocalendar()
    return f"{y}-W{w:02d}"


def _repo_root(start: Path) -> Path:
    """Git repo root containing `start` — layout-independent (no hard-counted depth)."""
    try:
        out = subprocess.run(["git", "rev-parse", "--show-toplevel"],
                             cwd=str(start), capture_output=True, text=True, check=True)
        return Path(out.stdout.strip())
    except (subprocess.CalledProcessError, FileNotFoundError):
        return start.parent          # fallback: board's parent == repo root in the agile-board layout


def regenerate_index(cards: list[Card], root: Path) -> None:
    lines = ["# Kanban — Card Index (auto-generated by reconcile.py)",
             f"> Generated {date.today().isoformat()}. Do not hand-edit.", ""]
    by_id = {c.id: c for c in cards}
    epics = sorted((c for c in cards if c.is_epic), key=lambda c: c.id)
    lines += ["## Epics", "", "| ID | Children | Done children |", "|---|---|---|"]
    for e in epics:
        done = sum(1 for k, _ in e.children
                   if by_id.get(k) and by_id[k].lane in ("07_Done", "08_Cancelled"))
        kids = ", ".join(k for k, _ in e.children) or "—"
        lines.append(f"| {e.id} | {kids} | {done}/{len(e.children)} |")
    lines += ["", "## Stories by lane", ""]
    for lane in STATE_LANES:
        ids = sorted(c.id for c in cards if c.lane == lane and not c.is_epic)
        if ids:
            lines.append(f"- **{lane}** ({len(ids)}): {', '.join(ids)}")
    (root / "index.md").write_text("\n".join(lines) + "\n", encoding="utf-8")


def _dest_dir(root: Path, lane: str) -> Path:
    return root / lane / iso_week_folder() if lane == "07_Done" else root / lane


def _move(src: Path, dst_dir: Path, use_git: bool) -> None:
    dst_dir.mkdir(parents=True, exist_ok=True)
    dst = dst_dir / src.name
    if use_git:
        # cwd = repo root so `git mv` works even when invoked from a hook with a different cwd
        subprocess.run(["git", "mv", str(src), str(dst)], check=True, cwd=str(_repo_root(BOARD)))
    else:
        shutil.move(str(src), str(dst))


def apply_moves(cards: list[Card], root: Path, use_git: bool = True) -> list[str]:
    log = []
    for c in cards:
        mv = planned_move(c)
        if mv:
            _move(c.path, _dest_dir(root, mv), use_git)
            log.append(f"{c.id}: {c.lane} -> {mv}")
    return log


def autotick_epics(cards: list[Card], use_git: bool = True) -> list[str]:
    """Rewrite epic ## Children checkboxes to match each child's real lane."""
    by_id = {c.id: c for c in cards}
    log = []
    for e in (c for c in cards if c.is_epic and c.lane == EPICS_DIR):
        text = e.path.read_text(encoding="utf-8", errors="replace")
        changed = False
        out = []
        for line in text.splitlines():
            m = AC_RE.match(line)
            if m:
                idm = ID_RE.search(m.group(2))
                if idm and idm.group(1) in by_id:
                    done = by_id[idm.group(1)].lane in ("07_Done", "08_Cancelled")
                    want = "x" if done else " "
                    if m.group(1).lower() != want:
                        line = line.replace(f"- [{m.group(1)}]", f"- [{want}]", 1)
                        changed = True
            out.append(line)
        if changed:
            e.path.write_text("\n".join(out) + ("\n" if text.endswith("\n") else ""),
                              encoding="utf-8")
            log.append(f"{e.id}: child ticks synced")
    return log


def print_report(rep: list[dict]) -> None:
    if not rep:
        print("Board clean — zero drift.")
        return
    order = ["move", "flag", "ghost_child", "child_tick", "epic_complete"]
    for kind in order:
        items = [r for r in rep if r["kind"] == kind]
        if not items:
            continue
        print(f"\n## {kind} ({len(items)})")
        for r in items:
            print("  " + ", ".join(f"{k}={v}" for k, v in r.items() if k != "kind"))


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="AI-Agile board reconciler")
    ap.add_argument("--apply", action="store_true", help="auto-apply safe moves (git mv)")
    ap.add_argument("--no-git", action="store_true", help="move with shutil, not git")
    ap.add_argument("--root", default=str(BOARD))
    args = ap.parse_args(argv)
    root = Path(args.root)
    cards = scan_board(root)
    rep = build_report(cards)
    print_report(rep)
    if args.apply:
        moved = apply_moves(cards, root, use_git=not args.no_git)
        cards = scan_board(root)                       # re-scan after moves
        ticked = autotick_epics(cards, use_git=not args.no_git)
        for line in moved + ticked:
            print("APPLIED:", line)
    regenerate_index(scan_board(root), root)
    return 0


if __name__ == "__main__":
    sys.exit(main())
