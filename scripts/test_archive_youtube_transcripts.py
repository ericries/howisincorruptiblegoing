"""A blocked IP must stop the batch, not be hammered by it.

2026-12-07: once the transcript library was finally installed, all 25 pending
videos failed with IpBlocked. The script treated a block like any per-video
failure, moved to the next video, and retried each one in a second language,
so a blocked IP took 50 requests -- the behaviour most likely to extend a
block. A block is a property of the network, not of a video.
"""

from __future__ import annotations

import importlib.util
import json
from pathlib import Path

import pytest
from youtube_transcript_api._errors import IpBlocked

HERE = Path(__file__).resolve().parent
spec = importlib.util.spec_from_file_location("ayt", HERE / "archive-youtube-transcripts.py")
ayt = importlib.util.module_from_spec(spec)
spec.loader.exec_module(ayt)


@pytest.fixture
def two_videos(tmp_path, monkeypatch):
    entries = tmp_path / "entries"; entries.mkdir()
    for i, vid in enumerate(["aaaaaaaaaaa", "bbbbbbbbbbb"]):
        (entries / f"e{i}.json").write_text(json.dumps(
            {"id": f"e{i}", "source_url": f"https://www.youtube.com/watch?v={vid}"}))
    monkeypatch.setattr(ayt, "ENTRIES", entries)
    monkeypatch.setattr(ayt, "ARCHIVE", tmp_path / "transcripts")
    (tmp_path / "transcripts").mkdir()
    return tmp_path


def test_an_ip_block_stops_the_batch_after_one_request(two_videos, monkeypatch):
    calls = []

    class Blocked:
        def fetch(self, vid, languages=None):
            calls.append(vid)
            raise IpBlocked(vid)

    monkeypatch.setattr(ayt, "YouTubeTranscriptApi", Blocked)
    with pytest.raises(SystemExit) as e:
        ayt.main()
    assert e.value.code == 3
    assert calls == ["aaaaaaaaaaa"]          # one request, no language retry, no second video
