"""An entry may only point at an image git will actually deploy.

2026-12-05: backfill-quote-cards rewrote twenty entries to point at new
cards, the entries were committed and the PNGs were not, so for one commit
the live site referenced twenty images that existed only on this laptop.
Lint passed, because lint checks the FILESYSTEM and every file was on disk.
The site is built from git's index, so that is the surface to check.
"""

from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import check_image_refs_tracked as c  # noqa: E402


def test_a_ref_in_the_index_passes():
    entry = {"id": "e", "image": "/images/cards/e.png", "attribution_image": None}
    assert c.untracked_refs(entry, index={"public/images/cards/e.png"}) == []


def test_a_ref_on_disk_but_not_in_the_index_fails():
    entry = {"id": "e", "image": "/images/cards/e.png",
             "attribution_image": "/images/people/x.jpg"}
    assert c.untracked_refs(entry, index={"public/images/people/x.jpg"}) == ["/images/cards/e.png"]


def test_remote_and_empty_refs_are_not_this_checks_business():
    entry = {"id": "e", "image": "https://example.com/a.jpg", "attribution_image": ""}
    assert c.untracked_refs(entry, index=set()) == []
