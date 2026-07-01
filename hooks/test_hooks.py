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


if __name__ == "__main__":
    unittest.main()
