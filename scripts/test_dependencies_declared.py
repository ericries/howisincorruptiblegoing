"""Every third-party import must be declared in pyproject.toml.

Found 2026-12-07: `python3` on this machine resolves to ANOTHER project's
virtualenv (~/aai-ws/.venv). Pillow, which draws every quote card, and the
YouTube transcript library were whatever that environment happened to hold;
the transcript library was missing, so the free transcript route the scan
prompts depend on could not run, and the scripts' own advice was "pip
install", which there was no pip to do. Nothing in this repo said what it
needed. CLAUDE.md: everything the scanner needs lives in this repository.
"""

from __future__ import annotations

import ast
import re
import sys
import tomllib
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
# import name -> distribution name, where they differ
DIST = {"PIL": "pillow", "youtube_transcript_api": "youtube-transcript-api"}


def _sources() -> list[Path]:
    return [f for f in (REPO / "scripts").rglob("*.py") if "__pycache__" not in f.parts]


def _local_modules() -> set[str]:
    # Any module that lives anywhere under scripts/ (review_bot/, lib/, ...).
    names = {f.stem for f in _sources()} | {f.stem.replace("-", "_") for f in _sources()}
    names |= {d.name for d in (REPO / "scripts").rglob("*") if d.is_dir()}
    return names


def _imports() -> set[str]:
    # ast, not a regex: a docstring line that begins "from the ..." is prose.
    found: set[str] = set()
    for f in _sources():
        try:
            tree = ast.parse(f.read_text(errors="replace"))
        except SyntaxError:
            continue
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                found |= {a.name.split(".")[0] for a in node.names}
            elif isinstance(node, ast.ImportFrom) and node.module and node.level == 0:
                found.add(node.module.split(".")[0])
    return found


def _declared() -> set[str]:
    data = tomllib.loads((REPO / "pyproject.toml").read_text())
    deps = list(data.get("project", {}).get("dependencies", []))
    for group in data.get("dependency-groups", {}).values():
        deps += [d for d in group if isinstance(d, str)]
    return {re.split(r"[<>=!~\[; ]", d, 1)[0].strip().lower() for d in deps}


def test_every_third_party_import_is_declared():
    third = {m for m in _imports()
             if m not in sys.stdlib_module_names and m not in _local_modules() and m != "__future__"}
    missing = sorted(DIST.get(m, m).lower() for m in third if DIST.get(m, m).lower() not in _declared())
    assert not missing, f"declare in pyproject.toml: {missing}"


def test_the_transcript_route_the_prompts_rely_on_is_importable():
    import youtube_transcript_api  # noqa: F401


# --- scripts that need a third-party library run on the repo's Python ------------
# Declaring a dependency is half of it; the other half is running where it is
# installed. Bare `python3` here is another project's virtualenv, so a script
# that needs Pillow re-launches itself on ./.venv before importing it.

import os  # noqa: E402

THIRD = {"PIL", "requests", "youtube_transcript_api"}


def _guard_line(tree: ast.Module) -> int | None:
    for node in tree.body:
        for sub in ast.walk(node):
            if (isinstance(sub, ast.Call) and isinstance(sub.func, ast.Attribute)
                    and sub.func.attr == "ensure"
                    and isinstance(sub.func.value, ast.Name) and sub.func.value.id == "repo_python"):
                return node.lineno
    return None


def test_every_third_party_importer_switches_to_the_repo_python_first():
    offenders = []
    for f in _sources():
        if f.name.startswith("test_") or f.name == "repo_python.py":
            continue
        tree = ast.parse(f.read_text(errors="replace"))
        first = min((n.lineno for n in ast.walk(tree)
                     if isinstance(n, (ast.Import, ast.ImportFrom))
                     and ((n.names[0].name if isinstance(n, ast.Import) else (n.module or "")).split(".")[0] in THIRD)),
                    default=None)
        if first is None:
            continue
        g = _guard_line(tree)
        if g is None or g > first:
            offenders.append(f.name)
    assert not offenders, f"call repo_python.ensure() before the third-party import in: {offenders}"


def test_ensure_reexecs_onto_the_repo_venv(monkeypatch, tmp_path):
    from lib import repo_python
    venv = tmp_path / ".venv" / "bin"; venv.mkdir(parents=True)
    (venv / "python3").write_text("")
    calls = []
    monkeypatch.setattr(repo_python, "VENV", tmp_path / ".venv")
    monkeypatch.setattr(repo_python.os, "execv", lambda p, a: calls.append((p, a)))
    monkeypatch.delenv("REPO_PYTHON_REEXEC", raising=False)
    monkeypatch.setattr(repo_python.sys, "argv", ["scripts/generate_ig_card.py", "--x"])
    repo_python.ensure(_under_test=False)
    assert calls and calls[0][1][1:] == ["scripts/generate_ig_card.py", "--x"]


def test_ensure_is_a_no_op_without_a_venv(monkeypatch, tmp_path):
    from lib import repo_python
    monkeypatch.setattr(repo_python, "VENV", tmp_path / "absent")   # CI: review-bot has no .venv
    monkeypatch.setattr(repo_python.os, "execv", lambda *a: (_ for _ in ()).throw(AssertionError("execv")))
    repo_python.ensure(_under_test=False)
