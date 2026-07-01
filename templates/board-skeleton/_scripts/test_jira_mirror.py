import unittest, tempfile
from pathlib import Path
import reconcile as R
import jira_mirror as J


class BuildTest(unittest.TestCase):
    def _card(self, cid, lane, title="demo"):
        c = R.Card(cid, Path(f"{cid}.md"), lane, cid.startswith("E"))
        c.title = title
        return c

    def test_status_map(self):
        self.assertEqual(J.lane_to_status("02_Backlog"), "Backlog")
        self.assertEqual(J.lane_to_status("03_Planning"), "Planning")
        self.assertEqual(J.lane_to_status("04_InProgress"), "In Progress")
        self.assertEqual(J.lane_to_status("05_Review"), "Review")
        self.assertEqual(J.lane_to_status("06_Blocked"), "Blocked")
        self.assertEqual(J.lane_to_status("08_Cancelled"), "Cancelled")
        self.assertEqual(J.lane_to_status("07_Done"), "Done")

    def test_labels(self):
        labs = J.labels_for(self._card("S161", "05_Review"))
        self.assertIn("akw-id-S161", labs)
        self.assertIn("akw-review", labs)

    def test_issue_type(self):
        self.assertEqual(J.issue_type(self._card("E12", "Epics")), "Epic")
        self.assertEqual(J.issue_type(self._card("S5", "04_InProgress")), "Story")

    def test_payload_shape(self):
        p = J.build_fields(self._card("S5", "04_InProgress", "real ordering"), project="DEMO")
        self.assertEqual(p["project"]["key"], "DEMO")
        self.assertEqual(p["summary"], "S5 — real ordering")
        self.assertEqual(p["issuetype"]["name"], "Story")
        self.assertIn("akw-id-S5", p["labels"])
        self.assertEqual(p["description"]["type"], "doc")   # ADF


class KeyMapTest(unittest.TestCase):
    def test_parse_key(self):
        txt = "site=https://x.atlassian.net\nemail=a@b.com\nproject=DEMO\n"
        cfg = J.parse_key_text(txt)
        self.assertEqual(cfg["site"], "https://x.atlassian.net")
        self.assertEqual(cfg["project"], "DEMO")

    def test_load_key_env_token_and_prefix(self):
        import os
        saved = {k: os.environ.get(k) for k in
                 ("JIRA_SITE", "JIRA_EMAIL", "JIRA_PROJECT", "JIRA_API_TOKEN", "JIRA_LABEL_PREFIX")}
        try:
            os.environ["JIRA_SITE"] = "https://x.atlassian.net"
            os.environ["JIRA_EMAIL"] = "a@b.com"
            os.environ["JIRA_PROJECT"] = "DEMO"
            os.environ["JIRA_API_TOKEN"] = "envtoken"
            os.environ.pop("JIRA_LABEL_PREFIX", None)
            cfg = J.load_key(path=Path(tempfile.mkdtemp()) / "nope.jira.key")
            self.assertEqual(cfg["token"], "envtoken")       # token from env only
            self.assertEqual(cfg["project"], "DEMO")
            self.assertEqual(cfg["label_prefix"], "akw")     # default when unset
        finally:
            for k, v in saved.items():
                if v is None:
                    os.environ.pop(k, None)
                else:
                    os.environ[k] = v

    def test_map_roundtrip(self):
        d = Path(tempfile.mkdtemp())
        m = d / "jira_map.json"
        J.save_map({"S1": "OC-1"}, m)
        self.assertEqual(J.load_map(m), {"S1": "OC-1"})
        self.assertEqual(J.load_map(d / "nope.json"), {})

    def test_category_map(self):
        self.assertEqual(J.lane_to_category("02_Backlog"), "new")
        self.assertEqual(J.lane_to_category("04_InProgress"), "indeterminate")
        self.assertEqual(J.lane_to_category("05_Review"), "indeterminate")
        self.assertEqual(J.lane_to_category("07_Done"), "done")

    def test_epic_parent_map(self):
        epic = R.Card("E9", Path("E9.md"), "Epics", True, children=[("S1", False), ("S2", True)])
        story = R.Card("S1", Path("S1.md"), "04_InProgress", False)
        pm = J.epic_parent_map([epic, story])
        self.assertEqual(pm["S1"], "E9")


class DiffTest(unittest.TestCase):
    def _card(self, cid, lane, title="demo"):
        c = R.Card(cid, Path(f"{cid}.md"), lane, cid.startswith("E"))
        c.title = title
        return c

    def test_entry_accessors_both_forms(self):
        self.assertEqual(J.entry_key("SCRUM-1"), "SCRUM-1")          # legacy bare string
        self.assertIsNone(J.entry_hash("SCRUM-1"))
        self.assertEqual(J.entry_key({"key": "SCRUM-2", "hash": "h"}), "SCRUM-2")
        self.assertEqual(J.entry_hash({"key": "SCRUM-2", "hash": "h"}), "h")
        self.assertIsNone(J.entry_key(None))

    def test_fingerprint_changes_with_lane(self):
        a = J.card_fingerprint(self._card("S5", "03_Planning"), None, "Planning")
        b = J.card_fingerprint(self._card("S5", "04_InProgress"), None, "In Progress")
        self.assertNotEqual(a, b)                                     # a lane move is a real diff
        self.assertEqual(a, J.card_fingerprint(self._card("S5", "03_Planning"), None, "Planning"))

    def test_fingerprint_changes_with_parent(self):
        c = self._card("S5", "04_InProgress")
        self.assertNotEqual(J.card_fingerprint(c, None, "In Progress"),
                            J.card_fingerprint(c, "SCRUM-9", "In Progress"))

    def test_plan_verbs(self):
        c = self._card("S5", "04_InProgress")
        _, _, nm, _, fp = J.plan_card(c, {}, {})
        self.assertEqual(J.plan_card(c, {}, {})[0], "create")                       # not in map
        self.assertEqual(J.plan_card(c, {"S5": {"key": "X", "hash": "stale"}}, {})[0], "update")
        self.assertEqual(J.plan_card(c, {"S5": {"key": "X", "hash": fp}}, {})[0], "skip")


if __name__ == "__main__":
    unittest.main()
