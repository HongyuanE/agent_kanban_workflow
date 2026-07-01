#!/usr/bin/env python3
"""
Auto /update-board - detached worker for OurCafe.

Spawned (and forgotten) by autoboard_stop.py once its gates pass. Runs the full
/update-board sequence headless and WINDOWLESS:

  1. reconcile.py --apply   (auto-move cards by AC state, regen index)
  2. commit board moves     (scoped `git add` of the board dir only - never
                            `git add -A`, never `git push`)
  3. jira_mirror.py --push  (one-way Markdown -> Jira mirror)
  4. commit jira_map.json   (if the idempotency map changed)

Costs zero agent tokens and cannot be "forgotten." Everything is fail-soft: any
step that errors is logged and the worker moves on. Single-flight via a lockfile
(stale after LOCK_STALE_MIN minutes).

WINDOWS: every child process is launched with CREATE_NO_WINDOW + hidden
startupinfo so no console window ever flashes on screen.
"""
import os
import sys
import subprocess
from datetime import datetime, timezone
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import _board

LOCK_STALE_MIN = 15
CREATE_NO_WINDOW = 0x08000000

HOOK_DIR = os.path.dirname(os.path.abspath(__file__))  # ships with the plugin
PROJECT_ROOT = str(_board.project_root())              # the USER's repo
CLAUDE_DIR = os.path.join(PROJECT_ROOT, ".claude")
AB_DIR = os.path.join(CLAUDE_DIR, "autoboard")
LOCK = os.path.join(AB_DIR, ".lock")
LOG = os.path.join(AB_DIR, "autoboard.log")

SCRIPTS_DIR = str(_board.board_root() / "_scripts")
RECONCILE = os.path.join(SCRIPTS_DIR, "reconcile.py")
JIRA = os.path.join(SCRIPTS_DIR, "jira_mirror.py")
BOARD_DIR = str(_board.board_root())
JIRA_MAP = os.path.join(SCRIPTS_DIR, "jira_map.json")


def _win_silent_kwargs():
    if os.name != "nt":
        return {}
    si = subprocess.STARTUPINFO()
    si.dwFlags |= subprocess.STARTF_USESHOWWINDOW
    si.wShowWindow = 0  # SW_HIDE
    return {"startupinfo": si, "creationflags": CREATE_NO_WINDOW}


def log(msg):
    try:
        os.makedirs(AB_DIR, exist_ok=True)
        with open(LOG, "a", encoding="utf-8") as f:
            f.write("[%s] %s\n" % (datetime.now(timezone.utc).isoformat(), msg))
    except Exception:
        pass


def run(cmd, timeout):
    """Run a command at the repo root, windowless; return (rc, output). Never raises."""
    try:
        p = subprocess.run(cmd, cwd=PROJECT_ROOT, capture_output=True,
                           text=True, timeout=timeout, **_win_silent_kwargs())
        return p.returncode, (p.stdout or "") + (p.stderr or "")
    except Exception as e:
        return 1, "exception: %r" % (e,)


def acquire_lock():
    try:
        os.makedirs(AB_DIR, exist_ok=True)
        if os.path.exists(LOCK):
            age = datetime.now(timezone.utc).timestamp() - os.path.getmtime(LOCK)
            if age < LOCK_STALE_MIN * 60:
                return False
        with open(LOCK, "w", encoding="utf-8") as f:
            f.write(datetime.now(timezone.utc).isoformat())
        return True
    except Exception:
        return False


def release_lock():
    try:
        os.remove(LOCK)
    except Exception:
        pass


def staged_has_changes():
    rc, _ = run(["git", "diff", "--cached", "--quiet"], timeout=15)
    return rc != 0  # --quiet exits 1 when there ARE staged changes


def commit_scoped(path_rel, message):
    """Stage ONLY path_rel and commit if anything is staged. Returns hash|None."""
    run(["git", "add", "--", path_rel], timeout=20)
    if not staged_has_changes():
        return None
    rc, out = run(["git", "commit", "-m", message], timeout=30)
    if rc != 0:
        log("commit failed (%s): %s" % (path_rel, out.strip()[:300]))
        return None
    rc, h = run(["git", "rev-parse", "--short", "HEAD"], timeout=10)
    return h.strip() if rc == 0 else "committed"


def main():
    if not _board.board_exists():
        return
    if not acquire_lock():
        log("skip: another worker holds the lock")
        return
    try:
        py = sys.executable

        rc, out = run([py, RECONCILE, "--apply"], timeout=120)
        moved = "APPLIED:" in out
        log("reconcile rc=%d moved=%s" % (rc, moved))

        h1 = commit_scoped(BOARD_DIR,
                           "chore(board): auto /update-board reconcile [autoboard]")
        if h1:
            log("committed board moves @ %s" % h1)

        # Jira mirror is optional — only run when jira_mirror.py is present (Plan 4).
        if os.path.exists(JIRA):
            rc, out = run([py, JIRA, "--push"], timeout=180)
            log("jira push rc=%d" % rc)
            if rc != 0:
                log("jira output: %s" % out.strip()[:300])

            h2 = commit_scoped(JIRA_MAP,
                               "chore(board): auto jira map sync [autoboard]")
            if h2:
                log("committed jira_map @ %s" % h2)

        log("done")
    finally:
        release_lock()


if __name__ == "__main__":
    try:
        main()
    except Exception as e:
        log("worker crashed: %r" % (e,))
        release_lock()
        sys.exit(0)
