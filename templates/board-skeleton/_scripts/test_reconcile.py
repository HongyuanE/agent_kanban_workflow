import unittest, tempfile, shutil
from pathlib import Path
import reconcile as R

CARD = """# S999 — demo

## Status
**In Progress (2026-06-16).**

## Acceptance Criteria
- [x] AC1: compiles clean — because it must build.
- [ ] AC2 (HUMAN REVIEW): looks right on camera — because visual.
- [ ] AC3 (HUMAN ACTION): user imports the FBX — because only they can.

## Verification Log
- DONE 2026-06-16 (`abc123`).
"""


class ParseTest(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        (self.tmp / "04_InProgress").mkdir()
        self.p = self.tmp / "04_InProgress" / "S999-demo.md"
        self.p.write_text(CARD, encoding="utf-8")

    def tearDown(self):
        shutil.rmtree(self.tmp)

    def test_parse_card(self):
        c = R.parse_card(self.p, "04_InProgress")
        self.assertEqual(c.id, "S999")
        self.assertFalse(c.is_epic)
        self.assertEqual(len(c.acs), 3)
        self.assertTrue(c.acs[0].checked)
        self.assertTrue(c.acs[1].human_review)
        self.assertTrue(c.acs[2].human_action)
        self.assertTrue(c.has_vl)
        self.assertFalse(c.blocked_by)


def mk(acs, blocked=False, epic=False):
    return R.Card("S1", Path("x"), "04_InProgress", epic, acs, blocked, False)


class RouteTest(unittest.TestCase):
    def test_blocked_wins(self):
        c = mk([R.AC("a", False, False, False)], blocked=True)
        self.assertEqual(R.derive_lane(c), "06_Blocked")

    def test_all_checked_to_done(self):
        c = mk([R.AC("a", True, False, False), R.AC("b", True, False, True)])
        self.assertEqual(R.derive_lane(c), "07_Done")

    def test_only_human_review_left_to_review(self):
        c = mk([R.AC("a", True, False, False), R.AC("b", False, False, True)])
        self.assertEqual(R.derive_lane(c), "05_Review")

    def test_plain_unchecked_stays_inprogress(self):
        c = mk([R.AC("a", False, False, False), R.AC("b", False, False, True)])
        self.assertEqual(R.derive_lane(c), "04_InProgress")

    def test_no_acs_returns_none(self):
        self.assertIsNone(R.derive_lane(mk([])))

    def test_all_review_no_evidence_stays_inprogress(self):
        # all unchecked (HUMAN REVIEW), nothing done, no VL -> NOT ready for review (the S137 bug)
        c = mk([R.AC("a", False, False, True), R.AC("b", False, False, True)])
        self.assertEqual(R.derive_lane(c), "04_InProgress")

    def test_all_review_with_vl_to_review(self):
        c = R.Card("S1", Path("x"), "04_InProgress", False,
                   [R.AC("a", False, False, True)], has_vl=True)
        self.assertEqual(R.derive_lane(c), "05_Review")

    def test_epic_returns_none(self):
        self.assertIsNone(R.derive_lane(mk([R.AC("a", True, False, False)], epic=True)))

    def test_inprogress_label_awaiting_human(self):
        c = mk([R.AC("a", True, False, False), R.AC("b", False, True, False)])
        self.assertEqual(R.inprogress_label(c), "awaiting human action")

    def test_inprogress_label_agent(self):
        c = mk([R.AC("a", False, False, False)])
        self.assertEqual(R.inprogress_label(c), "agent-continuable")


class ScanTest(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        for d in R.STATE_LANES + [R.EPICS_DIR]:
            (self.tmp / d).mkdir(parents=True)
        (self.tmp / "04_InProgress" / "S5-done.md").write_text(
            "# S5\n## Acceptance Criteria\n- [x] AC1: builds — because.\n", encoding="utf-8")
        (self.tmp / "Epics" / "E9-demo.md").write_text(
            "# E9\n## Children\n- [ ] S5 — done one\n- [ ] S404 — ghost\n", encoding="utf-8")

    def tearDown(self):
        shutil.rmtree(self.tmp)

    def test_scan_finds_all(self):
        cards = R.scan_board(self.tmp)
        self.assertEqual({c.id for c in cards}, {"S5", "E9"})

    def test_report_flags_misplaced_and_ghost_child(self):
        cards = R.scan_board(self.tmp)
        rep = R.build_report(cards)
        moves = [r for r in rep if r["kind"] == "move" and r["id"] == "S5"]
        self.assertEqual(moves[0]["to"], "07_Done")
        ghosts = [r for r in rep if r["kind"] == "ghost_child"]
        self.assertEqual(ghosts[0]["child"], "S404")


class ArchivedTest(unittest.TestCase):
    """archived means an ISO-week subfolder (e.g. 07_Done/2026-W22), NOT a priority
    subfolder (02_Backlog/high). Backlog priority cards must stay scannable/flaggable."""
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        for d in R.STATE_LANES + [R.EPICS_DIR]:
            (self.tmp / d).mkdir(parents=True)
        # A backlog card in a priority subfolder that "looks Done" (all ACs checked).
        (self.tmp / "02_Backlog" / "high").mkdir()
        (self.tmp / "02_Backlog" / "high" / "S100-prio.md").write_text(
            "# S100\n## Acceptance Criteria\n- [x] AC1: builds — because.\n", encoding="utf-8")
        # A genuinely archived card in an ISO-week subfolder.
        (self.tmp / "07_Done" / "2026-W22").mkdir()
        (self.tmp / "07_Done" / "2026-W22" / "S200-old.md").write_text(
            "# S200\n## Acceptance Criteria\n- [x] AC1: builds — because.\n", encoding="utf-8")

    def tearDown(self):
        shutil.rmtree(self.tmp)

    def test_backlog_priority_not_archived(self):
        cards = {c.id: c for c in R.scan_board(self.tmp)}
        self.assertFalse(cards["S100"].archived)   # 02_Backlog/high is NOT an archive

    def test_week_subfolder_archived(self):
        cards = {c.id: c for c in R.scan_board(self.tmp)}
        self.assertTrue(cards["S200"].archived)    # 07_Done/2026-W22 IS an archive

    def test_backlog_priority_card_gets_flagged(self):
        # The whole point: a backlog priority card that looks Done must still be flagged,
        # not silently skipped as archived.
        rep = R.build_report(R.scan_board(self.tmp))
        flags = [r for r in rep if r["kind"] == "flag" and r["id"] == "S100"]
        self.assertEqual(len(flags), 1)


class ApplyTest(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        for d in R.STATE_LANES + [R.EPICS_DIR]:
            (self.tmp / d).mkdir(parents=True)
        (self.tmp / "04_InProgress" / "S7-x.md").write_text(
            "# S7\n## Acceptance Criteria\n- [x] AC1: ok — because.\n", encoding="utf-8")

    def tearDown(self):
        shutil.rmtree(self.tmp)

    def test_apply_moves_to_done_week(self):
        cards = R.scan_board(self.tmp)
        R.apply_moves(cards, self.tmp, use_git=False)
        week = R.iso_week_folder()
        self.assertTrue((self.tmp / "07_Done" / week / "S7-x.md").exists())
        self.assertFalse((self.tmp / "04_InProgress" / "S7-x.md").exists())


class EpicIdTest(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        (self.tmp / "Epics").mkdir()
        (self.tmp / "04_InProgress").mkdir()
        (self.tmp / "Epics" / "E08-latte.md").write_text("# E08\n", encoding="utf-8")
        (self.tmp / "04_InProgress" / "E08-1-fluids.md").write_text("# E08-1\n", encoding="utf-8")

    def tearDown(self):
        shutil.rmtree(self.tmp)

    def test_epic_vs_child(self):
        epic = R.parse_card(self.tmp / "Epics" / "E08-latte.md", "Epics")
        child = R.parse_card(self.tmp / "04_InProgress" / "E08-1-fluids.md", "04_InProgress")
        self.assertTrue(epic.is_epic)
        self.assertEqual(epic.id, "E08")
        self.assertFalse(child.is_epic)        # E08-1 is a child STORY, not an epic
        self.assertEqual(child.id, "E08-1")


class SafetyTest(unittest.TestCase):
    def test_blocked_not_pulled_to_inprogress(self):
        c = R.Card("S1", Path("x"), "06_Blocked", False, [R.AC("a", False, False, False)])
        self.assertIsNone(R.planned_move(c))

    def test_blocked_all_checked_autocloses(self):
        c = R.Card("S1", Path("x"), "06_Blocked", False, [R.AC("a", True, False, False)])
        self.assertEqual(R.planned_move(c), "07_Done")

    def test_archived_never_moves(self):
        c = R.Card("S1", Path("x"), "05_Review", False, [R.AC("a", True, False, False)],
                   archived=True)
        self.assertIsNone(R.planned_move(c))

    def test_inprogress_flows_to_done(self):
        c = R.Card("S1", Path("x"), "04_InProgress", False, [R.AC("a", True, False, False)])
        self.assertEqual(R.planned_move(c), "07_Done")


class HeadingVariantTest(unittest.TestCase):
    def test_acceptance_criteria_with_suffix(self):
        d = Path(tempfile.mkdtemp())
        (d / "05_Review").mkdir()
        p = d / "05_Review" / "S1.md"
        p.write_text("# S1\n## Acceptance Criteria (sketch)\n- [x] AC1 (HUMAN REVIEW): done.\n",
                     encoding="utf-8")
        c = R.parse_card(p, "05_Review")
        self.assertEqual(len(c.acs), 1)
        self.assertTrue(c.acs[0].checked and c.acs[0].human_review)
        self.assertEqual(R.derive_lane(c), "07_Done")  # all checked -> Done
        shutil.rmtree(d)


import subprocess


class RepoRootTest(unittest.TestCase):
    @unittest.skipUnless(shutil.which("git"), "git not available")
    def test_repo_root_is_git_toplevel(self):
        tmp = Path(tempfile.mkdtemp())
        try:
            subprocess.run(["git", "init", "-q"], cwd=tmp, check=True)
            board = tmp / "agile-board"
            board.mkdir()
            self.assertEqual(R._repo_root(board).resolve(), tmp.resolve())
        finally:
            shutil.rmtree(tmp, ignore_errors=True)


class ApplyGitTest(unittest.TestCase):
    @unittest.skipUnless(shutil.which("git"), "git not available")
    def test_apply_moves_with_real_git_mv(self):
        tmp = Path(tempfile.mkdtemp())
        try:
            subprocess.run(["git", "init", "-q"], cwd=tmp, check=True)
            subprocess.run(["git", "config", "user.email", "t@t"], cwd=tmp, check=True)
            subprocess.run(["git", "config", "user.name", "t"], cwd=tmp, check=True)
            board = tmp / "agile-board"
            for d in R.STATE_LANES + [R.EPICS_DIR]:
                (board / d).mkdir(parents=True)
            (board / "04_InProgress" / "S7-x.md").write_text(
                "# S7\n## Acceptance Criteria\n- [x] AC1: ok — because.\n", encoding="utf-8")
            subprocess.run(["git", "add", "-A"], cwd=tmp, check=True)
            subprocess.run(["git", "commit", "-qm", "init"], cwd=tmp, check=True)
            cards = R.scan_board(board)
            orig = R.BOARD
            R.BOARD = board                       # _move derives repo root from module BOARD
            try:
                R.apply_moves(cards, board, use_git=True)
            finally:
                R.BOARD = orig
            week = R.iso_week_folder()
            self.assertTrue((board / "07_Done" / week / "S7-x.md").exists())
            self.assertFalse((board / "04_InProgress" / "S7-x.md").exists())
        finally:
            shutil.rmtree(tmp, ignore_errors=True)


if __name__ == "__main__":
    unittest.main()
