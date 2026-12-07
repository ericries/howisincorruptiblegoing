#!/usr/bin/env python3
"""Words a title puts in quotation marks must be words its source contains.

    python3 scripts/title_quotes.py --vs-head <entry files>   # the hook
    python3 scripts/title_quotes.py --report                  # the backlog

Titles lead with what people said, and until 2026-12-07 nothing checked them:
the quote gate read only the blockquote. Repairing that gate's failures found
three titles misquoting their own sources, and a measurement found 73 of 423
quoted title fragments absent from capture, blockquote and transcript. See
docs/postmortems/2026-12-07-titles-quoted-what-sources-did-not-say.md.

A fragment of three words or more is checked; shorter ones are book titles and
coinages ("Incorruptible", "financial gravity"), not claims about a source.
Folding is the quote gate's own `normalise`, and ` … ` cuts are honoured, so a
title is held to exactly the standard a blockquote is.
"""

from __future__ import annotations

import argparse
import json
import re
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from quote_integrity import normalise  # noqa: E402

REPO = Path(__file__).resolve().parent.parent
CAPTURES = REPO / "data" / "archive" / "source-texts"
TRANSCRIPTS = REPO / "data" / "archive" / "transcripts"

# An opening mark after start/space/dash/colon/bracket; a closing mark before
# end/space/punctuation. An apostrophe inside a word ("Don't") is neither.
_QUOTED = re.compile(r"(?:^|(?<=[\s(\[—–:\-]))['‘“\"](.+?)['’”\"](?=$|[\s,.;:!?)\]—–\-])")
_CUT = re.compile(r"\s+(?:…|\.\.\.)\s+")
MIN_WORDS = 3


def fragments(title: str) -> list[str]:
    return [m for m in _QUOTED.findall(title or "") if len(m.split()) >= MIN_WORDS]


def _words(text: str) -> str:
    """The word sequence, punctuation and quote marks gone.

    A title is held to the words in their order. Quote marks a title cannot
    nest and punctuation it adds are editing; a changed word is a misquote.
    Padded with spaces so membership is a whole-word match.
    """
    toks = re.findall(r"\w+", normalise(text).replace("'", ""))
    return " " + " ".join(toks) + " "


def unsourced(title: str, source: str) -> list[str]:
    hay = _words(source or "")
    bad = []
    for frag in fragments(title):
        # Split on cuts BEFORE normalising, as the quote gate does: normalise
        # folds " … " into "..." with no space, which no cut pattern matches.
        parts = [_words(p) for p in _CUT.split(frag)]
        if any(p.strip() and p not in hay for p in parts):
            bad.append(frag)
    return bad


def _source(entry: dict) -> str | None:
    eid = entry.get("id", "")
    cap, tr = CAPTURES / f"{eid}.json", TRANSCRIPTS / f"{eid}.txt"
    if not cap.exists() and not tr.exists():
        return None
    parts = [str(entry.get("blockquote") or "")]
    if cap.exists():
        rec = json.loads(cap.read_text())
        # page_title: an episode or article's own title, which a title often
        # quotes and the body text rarely repeats.
        parts += [rec.get("full_text") or "", rec.get("page_title") or ""]
    if tr.exists():
        parts.append(tr.read_text(encoding="utf-8", errors="replace"))
    return "\n".join(parts)


def _head_title(path: Path) -> str | None:
    rel = path.resolve().relative_to(REPO)
    r = subprocess.run(["git", "show", f"HEAD:{rel}"], cwd=REPO, capture_output=True, text=True)
    if r.returncode != 0:
        return None
    try:
        return json.loads(r.stdout).get("title")
    except json.JSONDecodeError:
        return None


def main(argv: list[str]) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("files", nargs="*")
    ap.add_argument("--vs-head", action="store_true", help="only titles that are new or changed")
    ap.add_argument("--report", action="store_true", help="whole corpus, exit 0")
    a = ap.parse_args(argv)
    files = [Path(f) for f in a.files] or (sorted((REPO / "content" / "entries").glob("*.json")) if a.report else [])
    checked = unchecked = 0
    failures: list[tuple[str, str]] = []
    for p in files:
        if not p.exists():
            print(f"❌ {p}: no such file", file=sys.stderr)
            return 2
        e = json.loads(p.read_text())
        if a.vs_head and _head_title(p) == e.get("title"):
            continue
        if not fragments(e.get("title", "")):
            continue
        src = _source(e)
        if src is None:
            unchecked += 1
            continue
        checked += 1
        failures += [(e["id"], f) for f in unsourced(e.get("title", ""), src)]
    print(f"Title quotes: checked {checked} ({unchecked} with no capture, NOT checked) — "
          f"{len(failures)} quoted fragment(s) not in the source")
    for eid, f in failures:
        print(f"  ✗ {eid}: '{f}'")
    if failures and not a.report:
        print("\n  A title may only quote what its source says. Quote the exact words, "
              "mark a cut with ' … ', or drop the quotation marks.")
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
