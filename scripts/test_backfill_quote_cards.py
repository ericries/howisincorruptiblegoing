"""One undrawable card must not stop the others.

2026-12-08: generate-quote-card.py now refuses a quote its fonts cannot draw
(it used to draw boxes). backfill-quote-cards ran it with check=True, so a
single Thai, Hebrew or Chinese entry would have crashed every batch run.
"""

from __future__ import annotations

import importlib.util
import json
import subprocess
from pathlib import Path

HERE = Path(__file__).resolve().parent
spec = importlib.util.spec_from_file_location("bqc", HERE / "backfill-quote-cards.py")
bqc = importlib.util.module_from_spec(spec)
spec.loader.exec_module(bqc)


def test_an_undrawable_entry_is_skipped_and_the_rest_still_render(tmp_path, monkeypatch, capsys):
    entries = tmp_path / "entries"; entries.mkdir()
    cards = tmp_path / "cards"; cards.mkdir()
    for eid in ("a-thai", "b-latin"):
        (entries / f"{eid}.json").write_text(json.dumps({"id": eid, "image": None, "blockquote": "q"}))
    monkeypatch.setattr(bqc, "ENTRIES", entries)
    monkeypatch.setattr(bqc, "CARDS", cards)
    monkeypatch.setattr(bqc, "is_eligible", lambda d: True)

    def fake_run(cmd, **kw):
        if "a-thai" in cmd[2]:
            raise subprocess.CalledProcessError(1, cmd, stderr=b"Undrawable: the card fonts cannot draw")
        return subprocess.CompletedProcess(cmd, 0)
    monkeypatch.setattr(bqc.subprocess, "run", fake_run)
    monkeypatch.setattr(bqc.sys, "argv", ["backfill-quote-cards.py"])

    assert bqc.main() == 0
    assert json.loads((entries / "a-thai.json").read_text())["image"] is None
    assert json.loads((entries / "b-latin.json").read_text())["image"] == "/images/cards/b-latin.png"
    assert "a-thai" in capsys.readouterr().out
