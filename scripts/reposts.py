#!/usr/bin/env python3
"""Eric's LinkedIn reposts: his own flag that a post is book-related.

Usage:
  python3 scripts/reposts.py <author-feed.json>...       # open candidates
  python3 scripts/reposts.py --backlog                   # every saved author pull
  python3 scripts/reposts.py <files...> --full N         # print candidate N whole
  python3 scripts/reposts.py --record URL ship|skip "reason" [--entry ID]

2026-12-11: Eric asked whether we always scan his reposts. We did not. Only
the Mon/Wed/Fri comment-archive pull saw them, and it never feeds the
timeline; the daily scans saw a reposted post only if its own text named the
book or tagged him, and never knew he had reposted it. 152 reposts from late
October, about 45 shipped, six invisible to every daily lane.

A repost is a strong signal, judged at the usual bar (Eric, 2026-12-11): it
outweighs reach and engagement, never the hard rules -- exact quotes, no
critical reviews, nothing the book does not say. Every candidate gets one
recorded verdict in data/repost-judgments.json, so the backlog drains and a
judged post never returns.
"""
from __future__ import annotations

import argparse
import datetime as dt
import glob
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from quote_integrity import _url_key  # noqa: E402 -- one URL rule for the whole pipeline

ROOT = Path(__file__).resolve().parent.parent
ENTRIES = ROOT / "content" / "entries"
LEDGER = ROOT / "data" / "repost-judgments.json"
RAW = ROOT / "data" / "archive" / "linkedin-raw"
ERIC = "Eric Ries"
REPOSTED = f"{ERIC} reposted this"


def candidates(items: list[dict]) -> list[dict]:
    """Posts Eric reposted, once each, newest first.

    A plain repost arrives as the other person's post under the header
    "Eric Ries reposted this". A quote-share arrives as Eric's own post
    wrapping theirs; the wrapped post is the candidate and his line rides along.
    """
    out: dict[str, dict] = {}
    for it in items:
        author = (it.get("author") or {}).get("name")
        header = (it.get("header") or {}).get("text")
        inner = it.get("repost") or {}
        if header == REPOSTED and author and author != ERIC:
            c = {"kind": "repost", "url": it.get("linkedinUrl"), "author": author,
                 "headline": (it.get("author") or {}).get("info"), "text": it.get("content") or "",
                 "eric_note": None, "posted_at": (it.get("postedAt") or {}).get("date"), "item": it}
        elif author == ERIC and inner.get("linkedinUrl") and (inner.get("author") or {}).get("name") != ERIC:
            c = {"kind": "quote-share", "url": inner.get("linkedinUrl"),
                 "author": (inner.get("author") or {}).get("name"),
                 "headline": (inner.get("author") or {}).get("info"), "text": inner.get("content") or "",
                 "eric_note": it.get("content") or "", "posted_at": (it.get("postedAt") or {}).get("date"),
                 "item": inner}
        else:
            continue
        if c["url"]:
            out.setdefault(_url_key(c["url"]), c)
    return sorted(out.values(), key=lambda c: c["posted_at"] or "", reverse=True)


def shipped_keys(entries_dir: Path) -> set[str]:
    keys: set[str] = set()
    for f in entries_dir.glob("*.json"):
        d = json.loads(f.read_text())
        for s in [d.get("source_url")] + list(d.get("source_urls") or []):
            u = s.get("url") if isinstance(s, dict) else s
            if u:
                keys.add(_url_key(u))
    return keys


def open_candidates(items: list[dict], entries_dir: Path, judged: dict) -> list[dict]:
    shipped = shipped_keys(entries_dir)
    return [c for c in candidates(items)
            if _url_key(c["url"]) not in shipped and _url_key(c["url"]) not in judged]


def record(ledger: Path, url: str, decision: str, reason: str, *, today: str,
           entry_id: str | None = None) -> None:
    if decision not in ("ship", "skip"):
        raise ValueError("decision must be ship or skip")
    if not (reason or "").strip():
        raise ValueError("every verdict carries a reason")
    data = json.loads(ledger.read_text()) if ledger.exists() else {}
    data[_url_key(url)] = {"url": url, "decision": decision, "reason": reason.strip(),
                           "entry_id": entry_id, "judged": today}
    ledger.write_text(json.dumps(data, indent=2, ensure_ascii=False, sort_keys=True) + "\n")


def _load(paths: list[str]) -> list[dict]:
    items: list[dict] = []
    for p in paths:
        data = json.loads(Path(p).read_text())
        items += data if isinstance(data, list) else data.get("items", [])
    return items


def main(argv: list[str]) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("files", nargs="*")
    ap.add_argument("--backlog", action="store_true", help="read every saved author-feed pull")
    ap.add_argument("--full", type=int)
    ap.add_argument("--record", nargs=3, metavar=("URL", "DECISION", "REASON"))
    ap.add_argument("--entry")
    a = ap.parse_args(argv)
    if a.record:
        record(LEDGER, *a.record, today=dt.date.today().isoformat(), entry_id=a.entry)
        print("recorded")
        return 0
    files = list(a.files)
    if a.backlog:
        files += sorted(glob.glob(str(RAW / "*-comments-author.json")) + glob.glob(str(RAW / "*-reposts.json")))
    judged = json.loads(LEDGER.read_text()) if LEDGER.exists() else {}
    cands = open_candidates(_load(files), ENTRIES, judged)
    if a.full is not None:
        c = cands[a.full]
        print(f"{c['kind']} | {c['author']} | {c['headline']}\n{c['url']}\n{c['posted_at']}")
        if c["eric_note"]:
            print(f"ERIC'S NOTE: {c['eric_note']}")
        print("-" * 60 + "\n" + c["text"])
        return 0
    print(f"Reposts: {len(cands)} open (not shipped, not judged) from {len(files)} file(s).")
    for n, c in enumerate(cands):
        note = f"  [Eric: {c['eric_note'][:40]!r}]" if c["eric_note"] else ""
        print(f"[{n}] {(c['posted_at'] or '')[:10]} {c['author']} | {c['text'][:110]!r}{note}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
