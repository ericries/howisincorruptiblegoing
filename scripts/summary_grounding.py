#!/usr/bin/env python3
"""A summary may only name what its source names.

Blockquotes have been checked byte-for-byte against a capture since
2026-10-28. Summaries never were: they carry names, titles and affiliations,
and every one of those was taken on trust. On 2026-12-06 that trust produced
two invented authors for a book. The probe that followed found an invented
book title that had been live since July, in the summary and in
attribution_title both. See
docs/postmortems/2026-12-07-a-summary-named-what-its-source-did-not.md.

The check: every capitalised phrase in `summary` and `attribution_title` must
appear in the entry's GROUNDING TEXT, which is the captured source, its
transcript, the scraped author name, the verified blockquote and the source
URL. It deliberately excludes `title`, `attribution_title` and
`blockquote_source`. Those are written by the same hand, at the same moment,
as the summary, so one cannot vouch for another. That is exactly how "Moves
that Matter" sat in two fields for four months.

What counts as a name is decided by the corpus rather than a word list: a
capitalised word whose lowercase form is common across the captures and
transcripts is an everyday word that happens to open a sentence ("Her",
"Cites"), not a name. Measured on 2026-12-07 this narrowed 357 flagged
entries to 13, and most of what was left was real.

    python3 scripts/summary_grounding.py --vs-head <files>   # the hook
    python3 scripts/summary_grounding.py --report            # the backlog
"""

from __future__ import annotations

import argparse
import collections
import json
import re
import subprocess
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Callable, Optional

REPO = Path(__file__).resolve().parent.parent
CAPTURES = REPO / "data" / "archive" / "source-texts"
TRANSCRIPTS = REPO / "data" / "archive" / "transcripts"

# Names the whole site is about, or the platforms it reads. They need no
# per-entry source. Keep this short: every word here is a word the check
# stops looking at.
CANON = {
    "Eric", "Ries", "Incorruptible", "Lean", "Startup",
    "LinkedIn", "Goodreads", "TikTok", "YouTube", "Amazon", "Bluesky",
    "Instagram", "Substack", "X",
    "January", "February", "March", "April", "May", "June", "July", "August",
    "September", "October", "November", "December",
    "Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday",
}
CONNECTIVES = {"of", "the", "that", "and", "for", "a", "an", "in", "on", "to", "at", "&"}
EVERYDAY_THRESHOLD = 20

_CAP = r"[A-Z][\w'’\-]*"
_RUN = re.compile(rf"{_CAP}(?:\s+(?:(?:{'|'.join(c for c in CONNECTIVES if c != '&')}|&)\s+)*{_CAP})*")
_SENTENCE_START = re.compile(r"(?:^|[.!?:;]\s+|\n\s*|[—–]\s*)$")


@dataclass(frozen=True)
class Finding:
    field: str
    phrase: str


def _norm(s: str) -> str:
    s = s.replace("’", "'").replace("\u00a0", " ").lower()
    s = re.sub(r"[^\w'&]+", " ", s)
    return " " + re.sub(r"\s+", " ", s).strip() + " "


def _has(phrase: str, src: str) -> bool:
    # A possessive is stripped from the phrase ("Manny's" -> "Manny") but kept in
    # the source, so try the phrase with it as well.
    n = _norm(phrase)
    return n in src or (n.rstrip() + "'s ") in src


def _words(phrase: str) -> list[str]:
    return [w for w in phrase.split() if w.lower() not in CONNECTIVES]


def _phrases(text: str, ordinary: Callable[[str], bool]) -> list[str]:
    out: list[str] = []
    for m in _RUN.finditer(text):
        at_start = bool(_SENTENCE_START.search(text[: m.start()]))
        # A list of people is one run joined by "and"; check each name alone.
        for i, part in enumerate(re.split(r"\s+(?:and|&)\s+", m.group(0))):
            toks = part.split()
            # An everyday word opening a sentence is grammar, not a name.
            if i == 0 and at_start:
                while toks and ordinary(toks[0]) and toks[0] not in CANON:
                    toks = toks[1:]
            while toks and toks[0].lower() in CONNECTIVES:
                toks = toks[1:]
            while toks and toks[-1].lower() in CONNECTIVES:
                toks = toks[:-1]
            # "Reid Hoffman's Masters of Scale" is two names; "Ries's" is one.
            cur: list[str] = []
            for t in toks:
                m2 = re.match(r"^(.+?)['’]s?$", t)
                if m2 and re.search(r"['’]s?$", t):
                    cur.append(m2.group(1))
                    out.append(" ".join(cur))
                    cur = []
                else:
                    cur.append(t)
            while cur and cur[0].lower() in CONNECTIVES:
                cur = cur[1:]
            if cur:
                out.append(" ".join(cur))
    return [o for o in out if o]


def _grounded(phrase: str, src: str, ordinary: Callable[[str], bool]) -> bool:
    if _has(phrase, src):
        return True
    words = _words(phrase)
    # A short form of a sourced name: "Jeff Bussgang" against "Jeffrey
    # Bussgang". The surname must be a real name, not an everyday word, so
    # "Moves that Matter" cannot ground itself on "matter".
    if len(words) >= 2:
        first, last = words[0].lower(), words[-1].lower()
        if len(last) >= 4 and not ordinary(last) and re.search(rf"\b{re.escape(last)}\b", src):
            if re.search(rf"\b{re.escape(first)}", src):
                return True
    return False


def ungrounded(text: str, sources: str, ordinary: Callable[[str], bool],
               known: Callable[[str], bool] = lambda p: False) -> list[str]:
    src = _norm(sources)
    bad: list[str] = []

    def ok(p: str) -> bool:
        return _grounded(p, src, ordinary) or known(p)

    for phrase in _phrases(text, ordinary):
        words = _words(phrase)
        if not words:
            continue
        if any(w in CANON for w in words):
            # "the Eric Ries Show": the canon word carries no claim, but the
            # other real names in the phrase still do.
            rest = [w for w in words if w not in CANON and not ordinary(w)]
            bad += [w for w in rest if not ok(w)]
            continue
        if len(words) == 1 and ordinary(words[0]):
            continue
        if not ok(phrase):
            bad.append(phrase)
    return list(dict.fromkeys(bad))


def grounding_text(entry: dict, capture, transcript: Optional[str] = None) -> str:
    # The author's name: the SCRAPED one when the capture holds it, since
    # `attribution` is typed by hand and a typo would ground itself. Older
    # captures carry no author, so those fall back to the typed field.
    author = str(entry.get("attribution") or "")
    if isinstance(capture, dict):
        author = str(capture.get("author") or "") or author
        capture = "\n".join(str(capture.get(k) or "") for k in ("full_text", "author_headline"))
    parts = [capture or "", transcript or "", author,
             str(entry.get("blockquote") or ""), str(entry.get("source_url") or "")]
    return "\n".join(parts)


def check_entry(entry: dict, capture, ordinary: Callable[[str], bool],
                transcript: Optional[str] = None,
                fields: tuple[str, ...] = ("summary", "attribution_title"),
                known: Callable[[str], bool] = lambda p: False) -> Optional[list[Finding]]:
    if capture is None and transcript is None:
        return None  # unchecked, which is not the same as passed
    src = grounding_text(entry, capture, transcript)
    found: list[Finding] = []
    for field in fields:
        for phrase in ungrounded(str(entry.get(field) or ""), src, ordinary, known):
            found.append(Finding(field, phrase))
    return found


def fields_to_check(new: dict, old: dict) -> tuple[str, ...]:
    """Which fields this gate owns for one entry in one commit.

    A NEW entry: summary and attribution_title both. summary_drift.py returns
    None for a new entry by design, so nothing else checks it.
    An EXISTING entry: attribution_title only, when it changed. A rewritten
    summary on an existing entry is summary_drift's job, judged against the
    summary it replaces; checking it twice would make two gates disagree.
    """
    if not old:
        return ("summary", "attribution_title")
    return tuple(f for f in ("attribution_title",) if new.get(f) != old.get(f))


def corpus() -> tuple[Callable[[str], bool], Callable[[str], bool]]:
    """(ordinary, known), both derived from what sources actually wrote.

    Only captures and transcripts go in. Entry fields never do: a name
    repeated across my own summaries must not become "known" by repetition.
    """
    texts: list[str] = []
    for f in CAPTURES.glob("*.json"):
        try:
            texts.append(json.loads(f.read_text()).get("full_text") or "")
        except (json.JSONDecodeError, OSError):
            pass
    for f in TRANSCRIPTS.glob("*.txt"):
        texts.append(f.read_text(encoding="utf-8", errors="replace"))
    counts = collections.Counter(re.findall(r"\b[a-z][a-z'’\-]+\b", "\n".join(texts)))
    whole = _norm("\n".join(texts))
    return (lambda w: counts[w.lower()] >= EVERYDAY_THRESHOLD,
            lambda p: _has(p, whole))


def _load(eid: str) -> tuple[Optional[dict], Optional[str]]:
    cap = CAPTURES / f"{eid}.json"
    tr = TRANSCRIPTS / f"{eid}.txt"
    capture = json.loads(cap.read_text()) if cap.exists() else None
    transcript = tr.read_text(encoding="utf-8", errors="replace") if tr.exists() else None
    return capture, transcript


def _head(path: Path) -> dict:
    rel = path.resolve().relative_to(REPO)
    r = subprocess.run(["git", "show", f"HEAD:{rel}"], cwd=REPO, capture_output=True, text=True)
    try:
        return json.loads(r.stdout) if r.returncode == 0 else {}
    except json.JSONDecodeError:
        return {}


def main(argv: list[str]) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("files", nargs="*")
    ap.add_argument("--vs-head", action="store_true",
                    help="check only the fields whose text changed since HEAD")
    ap.add_argument("--report", action="store_true",
                    help="whole corpus, report only, exit 0")
    args = ap.parse_args(argv)

    files = [Path(f) for f in args.files] or (
        sorted((REPO / "content" / "entries").glob("*.json")) if args.report else [])
    if not files:
        return 0
    ordinary, known = corpus()
    checked = unchecked = 0
    failures: list[tuple[str, Finding]] = []
    for path in files:
        entry = json.loads(path.read_text())
        fields = ("summary", "attribution_title")
        if args.vs_head:
            fields = fields_to_check(entry, _head(path))
            if not fields:
                continue
        capture, transcript = _load(entry["id"])
        found = check_entry(entry, capture, ordinary, transcript, fields, known)
        if found is None:
            unchecked += 1
            continue
        checked += 1
        failures += [(entry["id"], f) for f in found]

    total = checked + unchecked
    print(f"Summary grounding: checked {checked}/{total} "
          f"({unchecked} with no capture, NOT checked) — {len(failures)} unsourced phrase(s)")
    for eid, f in failures:
        print(f"  ✗ {eid}  {f.field}: \"{f.phrase}\" is in neither the capture nor the transcript")
    if failures and not args.report:
        print("\n  A summary may only name what its source names. Take the name out, or "
              "capture the page that names it. Do not add it to CANON to get past this.")
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
