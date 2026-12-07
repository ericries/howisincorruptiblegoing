"""Run on this repo's Python, not whatever `python3` happens to be.

Bare `python3` on this machine is another project's virtualenv
(docs/postmortems/2026-12-07-the-repo-ran-on-another-projects-python.md).
A script that imports a third-party library calls ensure() first; if it was
started on the wrong interpreter it re-launches itself, same arguments, on
./.venv, which `uv sync` builds from pyproject.toml.

A no-op when there is no ./.venv (CI, where review-bot.yml installs its own),
when already running there, under pytest, or after one re-exec (no loops).
"""

from __future__ import annotations

import os
import sys
from pathlib import Path

VENV = Path(__file__).resolve().parent.parent.parent / ".venv"


def ensure(_under_test: bool | None = None) -> None:
    under_test = ("pytest" in sys.modules) if _under_test is None else _under_test
    py = VENV / "bin" / "python3"
    if under_test or not py.exists() or os.environ.get("REPO_PYTHON_REEXEC"):
        return
    try:
        if Path(sys.prefix).resolve() == VENV.resolve():
            return
    except OSError:
        return
    if not sys.argv or sys.argv[0] in ("", "-c", "-m"):
        return  # nothing to re-run
    os.environ["REPO_PYTHON_REEXEC"] = "1"
    os.execv(str(py), [str(py)] + sys.argv)
