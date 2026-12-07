#!/usr/bin/env python3
"""Fail if a staged entry points at an image that is not in git's index.

    python3 scripts/check_image_refs_tracked.py <entry files>   # the hook

Lint asks whether an image exists on DISK. The deployed site is built from
git, so a file that exists only on this laptop passes lint and 404s in
production. That happened on 2026-12-05 with twenty quote cards. The index
is the one surface that predicts what deploys; a file `git add`-ed in the
same commit is in it, so staging the image alongside the entry passes.
See docs/postmortems/2026-12-07-gates-read-a-different-surface.md.
"""

from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent


def untracked_refs(entry: dict, index: set[str]) -> list[str]:
    bad = []
    for key in ("image", "attribution_image"):
        v = entry.get(key)
        if isinstance(v, str) and v.startswith("/") and f"public{v}" not in index:
            bad.append(v)
    return bad


def git_index() -> set[str]:
    r = subprocess.run(["git", "ls-files", "--cached", "public/images"], cwd=REPO,
                       capture_output=True, text=True, check=True)
    return set(r.stdout.split("\n")) - {""}


def main(argv: list[str]) -> int:
    if not argv:
        return 0
    index = git_index()
    failures = []
    for f in argv:
        p = Path(f)
        if not p.exists():
            print(f"❌ {f}: no such file", file=sys.stderr)
            return 2
        entry = json.loads(p.read_text())
        failures += [(entry.get("id"), r) for r in untracked_refs(entry, index)]
    print(f"Image refs: checked {len(argv)} entr{'y' if len(argv) == 1 else 'ies'} against git's index — "
          f"{len(failures)} not tracked")
    for eid, r in failures:
        print(f"  ✗ {eid}: {r} is on disk but not in git. `git add public{r}` in this commit.")
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
