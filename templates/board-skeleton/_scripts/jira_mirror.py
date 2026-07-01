#!/usr/bin/env python3
"""One-way mirror: file-system Kanban -> Jira Cloud. Markdown stays source of truth;
nothing is ever read back from Jira. Pure stdlib. Run --dry-run (no creds) to preview;
--push to write to Jira (needs JIRA_API_TOKEN + a project key). Part of the
agent_kanban_workflow plugin; operates on <repo>/agile-board/."""
from __future__ import annotations
import argparse, base64, hashlib, json, os, sys, time, urllib.request, urllib.error
from pathlib import Path
import reconcile as R

SCRIPTS = Path(__file__).resolve().parent
KEY = SCRIPTS / ".jira.key"
MAP = SCRIPTS / "jira_map.json"
LABEL_PREFIX = "akw"   # Jira label prefix; overridden by config/env in load_key / main

LANE_STATUS = {   # 1:1 lane -> Jira status NAME (the 7-column board); matched first, category is fallback
    "02_Backlog": "Backlog", "03_Planning": "Planning",
    "04_InProgress": "In Progress", "05_Review": "Review",
    "06_Blocked": "Blocked", "Epics": "In Progress",
    "07_Done": "Done", "08_Cancelled": "Cancelled",
}
LABEL_SUFFIX = {
    "02_Backlog": "backlog", "03_Planning": "planning",
    "04_InProgress": "inprogress", "05_Review": "review",
    "06_Blocked": "blocked", "Epics": "epic",
    "07_Done": "done", "08_Cancelled": "cancelled",
}


LANE_CATEGORY = {   # status CATEGORY key — locale-independent (the project may be non-English)
    "02_Backlog": "new", "03_Planning": "new",
    "04_InProgress": "indeterminate", "05_Review": "indeterminate",
    "06_Blocked": "indeterminate", "Epics": "indeterminate",
    "07_Done": "done", "08_Cancelled": "done",
}


def lane_to_status(lane: str) -> str:
    return LANE_STATUS.get(lane, "To Do")


def lane_to_category(lane: str) -> str:
    return LANE_CATEGORY.get(lane, "new")


def issue_type(card: R.Card) -> str:
    return "Epic" if card.is_epic else "Story"


def labels_for(card: R.Card) -> list[str]:
    labs = [f"{LABEL_PREFIX}-id-{card.id}",
            f"{LABEL_PREFIX}-{LABEL_SUFFIX.get(card.lane, 'unknown')}"]
    if card.lane == "04_InProgress" and R.inprogress_label(card) == "awaiting human action":
        labs.append(f"{LABEL_PREFIX}-awaiting-human")
    return labs


def adf(text: str) -> dict:
    """Minimal Atlassian Document Format wrapper for a plain-text description."""
    paras = [{"type": "paragraph", "content": [{"type": "text", "text": line or " "}]}
             for line in (text or " ").splitlines() or [" "]]
    return {"type": "doc", "version": 1, "content": paras}


def describe(card: R.Card) -> str:
    lines = [f"[{card.lane}] — mirrored from the file-system Kanban (read-only).", ""]
    if card.acs:
        lines.append("Acceptance Criteria:")
        for a in card.acs:
            box = "[x]" if a.checked else "[ ]"
            tag = " (HUMAN REVIEW)" if a.human_review else (" (HUMAN ACTION)" if a.human_action else "")
            lines.append(f"  {box}{tag} {a.text}")
    if card.is_epic and card.children:
        lines.append("")
        lines.append("Children: " + ", ".join(k for k, _ in card.children))
    return "\n".join(lines)


def build_fields(card: R.Card, project: str) -> dict:
    return {
        "project": {"key": project},
        "summary": f"{card.id} — {card.title or 'untitled'}",
        "issuetype": {"name": issue_type(card)},
        "labels": labels_for(card),
        "description": adf(describe(card)),
    }


def parse_key_text(txt: str) -> dict:
    cfg = {}
    for line in txt.splitlines():
        line = line.strip()
        if line and "=" in line and not line.startswith("#"):
            k, v = line.split("=", 1)
            cfg[k.strip()] = v.strip()
    return cfg


def _read_context_jira() -> dict:
    """Non-secret Jira config from agile-board/_meta/context.md (## Jira section)."""
    out: dict = {}
    ctx = R.BOARD / "_meta" / "context.md"
    if not ctx.exists():
        return out
    for line in ctx.read_text(encoding="utf-8", errors="replace").splitlines():
        s = line.strip().lstrip("-").strip()
        low = s.lower()
        if low.startswith("project key:"):
            v = s.split(":", 1)[1].strip()
            if v and v != "_none_":
                out["project"] = v
        elif low.startswith("base url:"):
            v = s.split(":", 1)[1].strip()
            if v and v != "_none_":
                out["site"] = v
    return out


def load_key(path: Path = KEY, require_push: bool = True) -> dict:
    """Resolve Jira config. Precedence: environment > .jira.key > _meta/context.md.
    The API token is env-only (JIRA_API_TOKEN) — never read from a file."""
    cfg = dict(_read_context_jira())
    if path.exists():
        cfg.update({k: v for k, v in parse_key_text(path.read_text(encoding="utf-8")).items() if v})
    cfg["site"] = os.environ.get("JIRA_SITE", cfg.get("site", ""))
    cfg["email"] = os.environ.get("JIRA_EMAIL", cfg.get("email", ""))
    cfg["project"] = os.environ.get("JIRA_PROJECT", cfg.get("project", ""))
    cfg["token"] = os.environ.get("JIRA_API_TOKEN", "")          # env-only, never from file
    cfg["label_prefix"] = os.environ.get("JIRA_LABEL_PREFIX", cfg.get("label_prefix", "akw"))
    globals()["LABEL_PREFIX"] = cfg["label_prefix"]
    if require_push:
        for need in ("site", "email", "project"):
            if not cfg.get(need):
                raise SystemExit(
                    f"Jira config missing '{need}' — set env JIRA_{need.upper()}, or "
                    f"_scripts/.jira.key, or agile-board/_meta/context.md.")
        if not cfg["token"]:
            raise SystemExit("Set JIRA_API_TOKEN (never store the token in .jira.key).")
    return cfg


def load_map(path: Path = MAP) -> dict:
    return json.loads(path.read_text(encoding="utf-8")) if path.exists() else {}


def save_map(m: dict, path: Path = MAP) -> None:
    path.write_text(json.dumps(m, indent=2, sort_keys=True), encoding="utf-8")


# --- map entries: new form {"key": "SCRUM-1", "hash": "…"}; old form a bare "SCRUM-1" str ---
def entry_key(entry) -> str | None:
    """Jira issue key from a map entry (tolerates the legacy bare-string form)."""
    if entry is None:
        return None
    return entry["key"] if isinstance(entry, dict) else entry


def entry_hash(entry) -> str | None:
    """Last-pushed content fingerprint, or None for legacy/never-fully-synced entries."""
    return entry.get("hash") if isinstance(entry, dict) else None


def card_fingerprint(card: R.Card, parent_key: str | None, status_name: str) -> str:
    """Stable hash of everything a push would send for this card. If it matches the
    stored hash, the card is already in sync and needs no network call. Deliberately
    excludes the (constant) project key so it's comparable across runs/seeding."""
    payload = {
        "summary": f"{card.id} — {card.title or 'untitled'}",
        "type": issue_type(card),
        "labels": sorted(labels_for(card)),
        "description": describe(card),     # already encodes lane, ACs, epic children
        "parent": parent_key or "",
        "status": status_name,
    }
    blob = json.dumps(payload, sort_keys=True, ensure_ascii=False)
    return hashlib.sha256(blob.encode("utf-8")).hexdigest()[:16]


class JiraClient:
    def __init__(self, cfg: dict):
        self.base = cfg["site"].rstrip("/") + "/rest/api/3"
        tok = base64.b64encode(f"{cfg['email']}:{cfg['token']}".encode()).decode()
        self.headers = {"Authorization": f"Basic {tok}",
                        "Content-Type": "application/json", "Accept": "application/json"}

    TRANSIENT = {429, 500, 502, 503, 504}

    def _req(self, method: str, path: str, body: dict | None = None, tries: int = 4) -> dict:
        """One Jira REST call with exponential backoff on transient errors (429/5xx and
        network blips). Only a non-transient HTTP error (or the final retry) raises."""
        data = json.dumps(body).encode() if body is not None else None
        for attempt in range(tries):
            req = urllib.request.Request(self.base + path, data=data, headers=self.headers,
                                         method=method)
            try:
                with urllib.request.urlopen(req, timeout=30) as r:
                    raw = r.read().decode()
                    return json.loads(raw) if raw else {}
            except urllib.error.HTTPError as e:
                if e.code in self.TRANSIENT and attempt < tries - 1:
                    time.sleep(2 ** attempt)          # 1s, 2s, 4s
                    continue
                raise SystemExit(f"Jira {method} {path} -> {e.code}: {e.read().decode()[:400]}")
            except urllib.error.URLError as e:         # DNS/connection blip
                if attempt < tries - 1:
                    time.sleep(2 ** attempt)
                    continue
                raise SystemExit(f"Jira {method} {path} -> network error: {e}")
        raise SystemExit(f"Jira {method} {path} -> exhausted {tries} retries")

    def project_types_statuses(self, project: str) -> tuple[set, set]:
        """GET the project's real issue-type names + status names (defensive mapping)."""
        types, statuses = set(), set()
        try:
            data = self._req("GET", f"/project/{project}/statuses")
            for it in data:
                types.add(it.get("name", ""))
                for st in it.get("statuses", []):
                    statuses.add(st.get("name", ""))
        except SystemExit:
            pass
        return types, statuses

    def create_issue(self, fields: dict) -> str:
        return self._req("POST", "/issue", {"fields": fields})["key"]

    def update_issue(self, key: str, fields: dict) -> None:
        self._req("PUT", f"/issue/{key}", {"fields": fields})

    def get_issue(self, key: str) -> dict:
        return self._req("GET", f"/issue/{key}?fields=status,labels,issuetype,summary,parent")

    def transition_to(self, key: str, status_name: str, category_key: str | None = None) -> bool:
        """Transition to a status by NAME (the 1:1 7-column board); if no name match,
        fall back to status CATEGORY (locale-safe, e.g. before the English columns exist).
        Returns True on success (incl. 'already there / no transition needed'); False if a
        transient error blocked it. Non-fatal by design — the caller withholds the content
        hash on False so the next run retries, instead of the whole sync aborting."""
        try:
            ts = self._req("GET", f"/issue/{key}/transitions")["transitions"]
            match = next((t for t in ts
                          if t["to"]["name"].strip().lower() == status_name.strip().lower()), None)
            if not match and category_key:
                match = next((t for t in ts
                              if t["to"].get("statusCategory", {}).get("key") == category_key), None)
            if match:
                self._req("POST", f"/issue/{key}/transitions", {"transition": {"id": match["id"]}})
            return True
        except SystemExit as e:
            print(f"WARN transition {key} -> {status_name} failed (non-fatal): {str(e)[:120]}")
            return False


def epic_parent_map(cards: list[R.Card]) -> dict:
    """child-ID -> epic-ID, from each epic's Children list."""
    out = {}
    for e in (c for c in cards if c.is_epic):
        for kid, _ in e.children:
            out[kid] = e.id
    return out


def plan_card(card: R.Card, jmap: dict, parents: dict) -> tuple[str, str | None, str, str, str]:
    """Decide what this card needs: returns (verb, parent_key, status_name, category, fp).
    verb is create | update | skip. Resolves parent from the live map (epics push first,
    so a child sees its epic's key)."""
    pid = parents.get(card.id)
    parent_key = entry_key(jmap[pid]) if (pid and not card.is_epic and pid in jmap) else None
    nm, cat = lane_to_status(card.lane), lane_to_category(card.lane)
    fp = card_fingerprint(card, parent_key, nm)
    cur = jmap.get(card.id)
    if cur is None:
        verb = "create"
    elif entry_hash(cur) != fp:
        verb = "update"
    else:
        verb = "skip"
    return verb, parent_key, nm, cat, fp


def mirror(cards: list[R.Card], cfg: dict, jmap: dict, *, dry: bool,
           only: str | None = None, force: bool = False, prune: bool = False):
    """Diff-then-push. Only cards whose fingerprint changed (create/update) hit the network;
    everything else is skipped locally. Orphans (mapped, but the card is gone from the board)
    are warned about, and cancelled only with --prune."""
    client = None if dry else JiraClient(cfg)
    parents = epic_parent_map(cards)
    ordered = sorted(cards, key=lambda c: (not c.is_epic, c.id))   # epics first → child parent links resolve
    if only:
        ordered = [c for c in ordered if c.id == only]
    counts = {"create": 0, "update": 0, "skip": 0}
    for c in ordered:
        verb, parent_key, nm, cat, fp = plan_card(c, jmap, parents)
        if force and verb == "skip":
            verb = "update"
        counts[verb] += 1
        cur_key = entry_key(jmap.get(c.id))
        if dry:
            print(f"{verb:6} {c.id} -> {cur_key or '(new)'}  status={nm} type={issue_type(c)}")
            continue
        if verb == "skip":
            continue
        fields = build_fields(c, cfg["project"])
        if parent_key:
            fields["parent"] = {"key": parent_key}
        if verb == "create":
            key = client.create_issue(fields)
            jmap[c.id] = {"key": key, "hash": None}   # persist key first (crash-safe); hash after transition
            save_map(jmap)
            print(f"created {c.id} -> {key}")
        else:
            key = cur_key
            client.update_issue(key, fields)
            print(f"updated {c.id} -> {key}")
        ok = client.transition_to(key, nm, cat)
        jmap[c.id] = {"key": key, "hash": fp if ok else None}   # withhold hash if column move failed → retry next run
        save_map(jmap)
    # orphans: a key in the map whose card no longer exists on the board
    ids = {c.id for c in cards}
    orphans = sorted(k for k in jmap if k not in ids)
    for oid in orphans:
        okey = entry_key(jmap[oid])
        if prune and not dry:
            if client.transition_to(okey, "Cancelled", "done"):
                print(f"pruned {oid} -> {okey} (transitioned to Cancelled)")
        else:
            print(f"WARN orphan {oid} -> {okey} (card removed from board; use --prune to Cancel)")
    print(f"\nsummary: {counts['create']} create, {counts['update']} update, "
          f"{counts['skip']} skip, {len(orphans)} orphan"
          + ("  [dry-run, no network]" if dry else ""))


def seed_hashes(cards: list[R.Card], jmap: dict) -> int:
    """One-time migration / re-baseline: record each mapped card's current fingerprint
    WITHOUT any network. Use only when Jira is known to already match the board (e.g. right
    after a full push), so the next push correctly skips everything unchanged."""
    parents = epic_parent_map(cards)
    n = 0
    for c in sorted(cards, key=lambda c: (not c.is_epic, c.id)):
        if c.id not in jmap:
            continue
        pid = parents.get(c.id)
        parent_key = entry_key(jmap[pid]) if (pid and not c.is_epic and pid in jmap) else None
        fp = card_fingerprint(c, parent_key, lane_to_status(c.lane))
        jmap[c.id] = {"key": entry_key(jmap[c.id]), "hash": fp}
        n += 1
    save_map(jmap)
    return n


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="One-way Kanban -> Jira mirror (diff-based)")
    ap.add_argument("--dry-run", "--status", dest="dry", action="store_true",
                    help="print the create/update/skip/orphan plan; no network, no creds")
    ap.add_argument("--push", action="store_true", help="write changed cards to Jira (needs .jira.key)")
    ap.add_argument("--seed-hashes", action="store_true",
                    help="record current fingerprints locally (assumes Jira already matches the board); no network")
    ap.add_argument("--only", default=None, help="restrict to a single card ID")
    ap.add_argument("--force", action="store_true", help="push even cards whose fingerprint is unchanged")
    ap.add_argument("--prune", action="store_true",
                    help="transition orphaned issues (card deleted from board) to Cancelled; default warns only")
    ap.add_argument("--root", default=str(R.BOARD))
    args = ap.parse_args(argv)
    globals()["LABEL_PREFIX"] = os.environ.get("JIRA_LABEL_PREFIX", "akw")  # push overrides via load_key
    cards = R.scan_board(Path(args.root))
    if args.seed_hashes:
        jmap = load_map()
        n = seed_hashes(cards, jmap)
        print(f"seeded {n} fingerprints into {MAP.name} (no network)")
    elif args.push:
        cfg = load_key()
        jmap = load_map()
        mirror(cards, cfg, jmap, dry=False, only=args.only, force=args.force, prune=args.prune)
    else:  # default + --dry-run/--status: no network
        mirror(cards, {"project": "DRY"}, load_map(), dry=True, only=args.only, force=args.force, prune=args.prune)
    return 0


if __name__ == "__main__":
    sys.exit(main())
