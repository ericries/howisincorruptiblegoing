"""One failed card must not stop the others, and writing an entry must not mangle it.

2026-12-08: backfill-quote-cards ran the generator with check=True, so a
single failed render would have crashed every batch run.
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
            raise subprocess.CalledProcessError(1, cmd, stderr=b"Undrawable: text layout failed")
        return subprocess.CompletedProcess(cmd, 0)
    monkeypatch.setattr(bqc.subprocess, "run", fake_run)
    monkeypatch.setattr(bqc.sys, "argv", ["backfill-quote-cards.py"])

    assert bqc.main() == 0
    assert json.loads((entries / "a-thai.json").read_text())["image"] is None
    assert json.loads((entries / "b-latin.json").read_text())["image"] == "/images/cards/b-latin.png"
    assert "a-thai" in capsys.readouterr().out


# 2026-12-08: setting the image on the Thai entry rewrote its whole blockquote as
# \u0e40\u0e1b... escapes. Same data, but an entry nobody can read or grep --
# and grep is how authors and quotes are looked up before shipping.
def test_setting_the_image_keeps_non_ascii_text_literal(tmp_path, monkeypatch):
    entries = tmp_path / "entries"; entries.mkdir()
    cards = tmp_path / "cards"; cards.mkdir()
    (entries / "t.json").write_text(json.dumps({"id": "t", "image": None, "blockquote": "ความเชื่อ — it’s"},
                                               ensure_ascii=False))
    monkeypatch.setattr(bqc, "ENTRIES", entries)
    monkeypatch.setattr(bqc, "CARDS", cards)
    monkeypatch.setattr(bqc, "is_eligible", lambda d: True)
    monkeypatch.setattr(bqc.subprocess, "run", lambda cmd, **kw: subprocess.CompletedProcess(cmd, 0))
    monkeypatch.setattr(bqc.sys, "argv", ["backfill-quote-cards.py"])
    bqc.main()
    assert "ความเชื่อ — it’s" in (entries / "t.json").read_text()
