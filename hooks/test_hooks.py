import unittest, tempfile, os, shutil
from pathlib import Path
import _board


class BoardResolveTest(unittest.TestCase):
    def test_uses_claude_project_dir(self):
        tmp = Path(tempfile.mkdtemp())
        try:
            (tmp / "agile-board").mkdir()
            old = os.environ.get("CLAUDE_PROJECT_DIR")
            os.environ["CLAUDE_PROJECT_DIR"] = str(tmp)
            try:
                self.assertEqual(_board.board_root().resolve(), (tmp / "agile-board").resolve())
            finally:
                if old is None:
                    os.environ.pop("CLAUDE_PROJECT_DIR", None)
                else:
                    os.environ["CLAUDE_PROJECT_DIR"] = old
        finally:
            shutil.rmtree(tmp, ignore_errors=True)

    def test_board_exists_false_when_absent(self):
        tmp = Path(tempfile.mkdtemp())
        try:
            os.environ["CLAUDE_PROJECT_DIR"] = str(tmp)
            self.assertFalse(_board.board_exists())
        finally:
            os.environ.pop("CLAUDE_PROJECT_DIR", None)
            shutil.rmtree(tmp, ignore_errors=True)


import _nextid


class NextIdTest(unittest.TestCase):
    def test_next_story_id_from_board(self):
        tmp = Path(tempfile.mkdtemp())
        try:
            (tmp / "agile-board" / "02_Backlog").mkdir(parents=True)
            (tmp / "agile-board" / "07_Done" / "2026-W22").mkdir(parents=True)
            (tmp / "agile-board" / "02_Backlog" / "S7-a.md").write_text("# S7\n", encoding="utf-8")
            (tmp / "agile-board" / "07_Done" / "2026-W22" / "S41-b.md").write_text("# S41\n", encoding="utf-8")
            self.assertEqual(_nextid.next_story_id(tmp / "agile-board"), "S42")
        finally:
            shutil.rmtree(tmp, ignore_errors=True)

    def test_next_id_empty_board_is_s1(self):
        tmp = Path(tempfile.mkdtemp())
        try:
            (tmp / "agile-board").mkdir(parents=True)
            self.assertEqual(_nextid.next_story_id(tmp / "agile-board"), "S1")
        finally:
            shutil.rmtree(tmp, ignore_errors=True)

    def test_epic_children_do_not_bump_story_counter(self):
        tmp = Path(tempfile.mkdtemp())
        try:
            b = tmp / "agile-board" / "Epics"; b.mkdir(parents=True)
            (b / "E10-mission.md").write_text("# E10\n", encoding="utf-8")
            (tmp / "agile-board" / "04_InProgress").mkdir(parents=True)
            (tmp / "agile-board" / "04_InProgress" / "E10-2-slice.md").write_text("# E10-2\n", encoding="utf-8")
            board = tmp / "agile-board"
            self.assertEqual(_nextid.next_story_id(board), "S1")   # no S cards -> S1
            self.assertEqual(_nextid.next_epic_id(board), "E11")   # highest E10 -> E11
        finally:
            shutil.rmtree(tmp, ignore_errors=True)


if __name__ == "__main__":
    unittest.main()
