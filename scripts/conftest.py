"""Tests must never write live state.

Found 2026-12-07: five comment-archive tests called the real watermark writer,
so every test run marked the LinkedIn comment archive as having just run. That
is the clock scan_catchup reads to decide whether a Monday/Wednesday/Friday run
was missed, and the clock choose_posted_limit reads to size the next pull: a
test run could hide a missed run and shrink a week-long window to 24 hours.
The same tests wrote 30 fixture records into the committed
data/comment-skips.json. See
docs/postmortems/2026-12-07-the-tests-wrote-the-live-clock.md.

Two layers: every test gets scan_state pointed at a temporary directory, and
the whole session fails if any live state file changed while it ran -- which
catches the next test that writes one some other way.
"""

from __future__ import annotations

import hashlib
import sys
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(Path(__file__).resolve().parent))

LIVE = [
    REPO / "data" / "archive" / ".scan-state.json",
    REPO / "data" / "archive" / ".pending-runs.json",
    REPO / "data" / "archive" / ".gap-acks.json",
    REPO / "data" / "comment-skips.json",
    REPO / "data" / "goodreads-declines.json",
    REPO / "data" / "cron-roll-log.json",
    REPO / "data" / "archive" / ".linkedin-capture-attempts.json",
    REPO / "data" / "archive" / ".linkedin-batch-pending.json",
    REPO / "data" / "list-watch-seen.json",
    REPO / "data" / "repost-judgments.json",
    REPO / "data" / "cron-fires.json",
]


def _fingerprint() -> dict[Path, str | None]:
    return {p: (hashlib.sha256(p.read_bytes()).hexdigest() if p.exists() else None) for p in LIVE}


@pytest.fixture(scope="session", autouse=True)
def live_state_is_untouched():
    before = _fingerprint()
    yield
    changed = [str(p.relative_to(REPO)) for p, h in _fingerprint().items() if before[p] != h]
    assert not changed, f"a test wrote live state: {changed}"


@pytest.fixture(autouse=True)
def _scan_state_in_a_temp_dir(tmp_path, monkeypatch):
    import scan_state
    d = tmp_path / "scan-state"
    d.mkdir()
    monkeypatch.setattr(scan_state, "STATE_PATH", d / ".scan-state.json")
    monkeypatch.setattr(scan_state, "PENDING_PATH", d / ".pending-runs.json")
    monkeypatch.setattr(scan_state, "ACKS_PATH", d / ".gap-acks.json")
