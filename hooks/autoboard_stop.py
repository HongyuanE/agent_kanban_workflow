#!/usr/bin/env python3
"""
Auto /update-board - Stop-hook gate for OurCafe.

WHY a Stop hook (and not a timer): a Stop hook fires only when an agent
*finishes a turn*. It is therefore activity-gated by construction - if nobody
is working, no turns happen, so this never fires. That matches the ask:
"don't keep pushing every 5 minutes even if no one is there."

This file is the THIN GATE only. It returns in well under a second so the
agent's stop is never delayed. The real work (reconcile -> commit -> Jira push)
is done by a DETACHED worker, autoboard_run.py, spawned and forgotten here. We
never emit a `block` decision - the session is always allowed to stop.

WINDOWS: every subprocess is launched WINDOWLESS (CREATE_NO_WINDOW + hidden
startupinfo) and the worker is spawned detached with no console, so nothing
flashes on screen.

Three gates, all must pass before we spawn the worker:
  1. ENABLED  - default ON; disabled by creating .claude/autoboard/OFF.
  2. COOLDOWN - at most one auto-run per COOLDOWN_MIN minutes.
  3. BOARD DIRTY - only run when there are uncommitted changes under
                   Ourcafe_Documents/AI_Agile/.

Safety: FAIL-OPEN. Any error -> exit 0 (allow stop). The cooldown stamp is
written *before* spawning, so a slow/failing worker cannot cause a re-spawn
within the cooldown window.
"""
import os
import sys
import subprocess
from datetime import datetime, timezone, timedelta
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import _board

COOLDOWN_MIN = 20  # minutes; minimum gap between auto-runs

HOOK_DIR = os.path.dirname(os.path.abspath(__file__))  # ships with the plugin
PROJECT_ROOT = str(_board.project_root())              # the USER's repo
CLAUDE_DIR = os.path.join(PROJECT_ROOT, ".claude")     # per-project state lives here
AB_DIR = os.path.join(CLAUDE_DIR, "autoboard")
OFF = os.path.join(AB_DIR, "OFF")
LAST_RUN = os.path.join(AB_DIR, "last_run.txt")
WORKER = os.path.join(HOOK_DIR, "autoboard_run.py")    # sibling, ships with the plugin
BOARD_REL = _board.BOARD_DIRNAME                        # "agile-board"

CREATE_NO_WINDOW = 0x08000000
CREATE_NEW_PROCESS_GROUP = 0x00000200


def _win_silent_kwargs():
    """Return subprocess kwargs that suppress any console window on Windows."""
    if os.name != "nt":
        return {}
    si = subprocess.STARTUPINFO()
    si.dwFlags |= subprocess.STARTF_USESHOWWINDOW
    si.wShowWindow = 0  # SW_HIDE
    return {"startupinfo": si, "creationflags": CREATE_NO_WINDOW}


def allow():
    sys.exit(0)


def cooldown_active():
    try:
        with open(LAST_RUN, encoding="utf-8") as f:
            ts = datetime.fromisoformat(f.read().strip())
        if ts.tzinfo is None:
            ts = ts.replace(tzinfo=timezone.utc)
        return datetime.now(timezone.utc) - ts < timedelta(minutes=COOLDOWN_MIN)
    except Exception:
        return False


def board_dirty():
    try:
        out = subprocess.run(
            ["git", "status", "--porcelain", "--", BOARD_REL],
            cwd=PROJECT_ROOT, capture_output=True, text=True, timeout=8,
            **_win_silent_kwargs(),
        )
        return out.returncode == 0 and out.stdout.strip() != ""
    except Exception:
        return False


def stamp_now():
    try:
        os.makedirs(AB_DIR, exist_ok=True)
        with open(LAST_RUN, "w", encoding="utf-8") as f:
            f.write(datetime.now(timezone.utc).isoformat())
    except Exception:
        pass


def spawn_worker():
    """Launch the worker fully detached AND windowless so nothing flashes."""
    try:
        # Prefer pythonw.exe (no console) on Windows; fall back to python.
        exe = sys.executable
        if os.name == "nt":
            cand = os.path.join(os.path.dirname(exe), "pythonw.exe")
            if os.path.exists(cand):
                exe = cand
        kwargs = dict(cwd=PROJECT_ROOT,
                      stdin=subprocess.DEVNULL,
                      stdout=subprocess.DEVNULL,
                      stderr=subprocess.DEVNULL,
                      close_fds=True)
        if os.name == "nt":
            si = subprocess.STARTUPINFO()
            si.dwFlags |= subprocess.STARTF_USESHOWWINDOW
            si.wShowWindow = 0  # SW_HIDE
            kwargs["startupinfo"] = si
            kwargs["creationflags"] = CREATE_NO_WINDOW | CREATE_NEW_PROCESS_GROUP
        else:
            kwargs["start_new_session"] = True
        subprocess.Popen([exe, WORKER], **kwargs)
    except Exception:
        pass


def main():
    try:
        sys.stdin.read()
    except Exception:
        pass

    if not _board.board_exists():
        allow()
    if os.path.exists(OFF):
        allow()
    if not os.path.exists(WORKER):
        allow()
    if cooldown_active():
        allow()
    if not board_dirty():
        allow()

    stamp_now()
    spawn_worker()
    allow()


if __name__ == "__main__":
    try:
        main()
    except SystemExit:
        raise
    except Exception:
        sys.exit(0)  # fail-open: never trap or delay a session on a hook bug
