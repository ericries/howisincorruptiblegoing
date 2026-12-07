#!/usr/bin/env python3
"""
Backfill local transcript archive for every shipped entry with a YouTube URL.

The archive lives in data/archive/transcripts/<entry-id>.txt and is gitignored —
this is for local re-grep only, never deployed to the site.

Idempotent: skips entries whose transcript file already exists. Run any time.
"""
import json
import glob
import re
import sys
from pathlib import Path

import sys as _sys, pathlib as _pl  # noqa: E401
_sys.path.insert(0, str(_pl.Path(__file__).resolve().parent))
from lib import repo_python  # noqa: E402 -- run on ./.venv, see lib/repo_python.py
repo_python.ensure()
try:
    from youtube_transcript_api import YouTubeTranscriptApi
    from youtube_transcript_api._errors import TranscriptsDisabled, NoTranscriptFound, VideoUnavailable
    from youtube_transcript_api._errors import IpBlocked, RequestBlocked
except ImportError:
    sys.stderr.write("youtube-transcript-api is missing from this interpreter. Run `uv sync`, "
                     "then use .venv/bin/python3 (see pyproject.toml).\n")
    sys.exit(1)

ROOT = Path(__file__).resolve().parent.parent
ENTRIES = ROOT / "content" / "entries"
ARCHIVE = ROOT / "data" / "archive" / "transcripts"
ARCHIVE.mkdir(parents=True, exist_ok=True)

VID_RE = re.compile(r"youtube\.com/watch\?v=([\w-]{11})|youtu\.be/([\w-]{11})")


def extract_vid(url):
    if not url:
        return None
    m = VID_RE.search(url)
    return m.group(1) or m.group(2) if m else None


def fetch_transcript(vid):
    """Try fetching English transcript first, fall back to any available language."""
    api = YouTubeTranscriptApi()
    try:
        segments = api.fetch(vid, languages=["en"])
    except (IpBlocked, RequestBlocked):
        raise  # the network, not the video: retrying in another language is a second hit
    except Exception:
        try:
            segments = api.fetch(vid)
        except (IpBlocked, RequestBlocked):
            raise
        except Exception as e:
            return None, str(e)
    text = " ".join(s.text for s in segments)
    return text, None


def main():
    fetched = 0
    skipped = 0
    failed = 0
    failures = []
    for path in sorted(ENTRIES.glob("*.json")):
        try:
            d = json.loads(path.read_text())
        except Exception:
            continue
        entry_id = d.get("id") or path.stem
        out = ARCHIVE / f"{entry_id}.txt"
        if out.exists():
            skipped += 1
            continue
        vid = None
        for url in [d.get("source_url"), d.get("video_url")]:
            vid = extract_vid(url)
            if vid:
                break
        if not vid:
            continue
        try:
            text, err = fetch_transcript(vid)
        except (IpBlocked, RequestBlocked):
            # A block is a property of this IP, not of a video. Every further
            # request extends it, so stop the batch and say so. Retry later,
            # or from another network; nothing per-video will help.
            sys.stderr.write(f"\n⛔ YouTube is blocking this IP (stopped at {entry_id}). "
                             f"{fetched} fetched before the block. Retry later; do not loop.\n")
            sys.exit(3)
        if text is None:
            failed += 1
            failures.append((entry_id, vid, err[:120] if err else "unknown"))
            continue
        out.write_text(text)
        fetched += 1
        print(f"  ✓ {entry_id} ({len(text):,} chars)")
    print(f"\nFetched {fetched}; skipped (already cached) {skipped}; failed {failed}")
    if failures:
        print("\nFailures:")
        for entry_id, vid, err in failures:
            print(f"  ✗ {entry_id}  vid={vid}  {err}")


if __name__ == "__main__":
    main()
