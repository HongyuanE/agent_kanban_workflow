"""Shared board locator for agent_kanban_workflow hooks.
Plugin hooks run with cwd = the user's project and CLAUDE_PROJECT_DIR set by the harness.
Never use __file__ to find the board — that points into the plugin install dir."""
from __future__ import annotations
import os, subprocess
from pathlib import Path

BOARD_DIRNAME = "agile-board"


def git_toplevel(start: Path) -> Path | None:
    try:
        out = subprocess.run(["git", "rev-parse", "--show-toplevel"],
                             cwd=str(start), capture_output=True, text=True, check=True)
        return Path(out.stdout.strip())
    except (subprocess.CalledProcessError, FileNotFoundError):
        return None


def project_root() -> Path:
    env = os.environ.get("CLAUDE_PROJECT_DIR")
    if env:
        return Path(env)
    cwd = Path.cwd()
    return git_toplevel(cwd) or cwd


def board_root() -> Path:
    return project_root() / BOARD_DIRNAME


def board_exists() -> bool:
    return board_root().is_dir()


def reconcile_path() -> Path:
    return board_root() / "_scripts" / "reconcile.py"
