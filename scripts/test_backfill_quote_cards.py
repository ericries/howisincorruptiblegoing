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


# 2027-01-01: 55 face-bearing entries shipped with no card because scans ran the
# backfill on chosen ids instead of bare, and nothing noticed. --check is the
# pre-commit gate: given entry files, it fails on any that still need a card.
def _write(entries, eid, **kw):
    d = {"id": eid, "type": "endorsement", "image": None, "blockquote": "q",
         "blockquote_source": "Someone on LinkedIn", **kw}
    p = entries / f"{eid}.json"
    p.write_text(json.dumps(d))
    return p


def test_check_fails_on_an_entry_that_still_needs_a_card(tmp_path, monkeypatch, capsys):
    entries = tmp_path / "entries"; entries.mkdir()
    p = _write(entries, "needs-card", attribution_image="/images/people/x.jpg")
    monkeypatch.setattr(bqc.sys, "argv", ["backfill-quote-cards.py", "--check", str(p)])
    assert bqc.main() == 1
    assert "needs-card" in capsys.readouterr().out


def test_check_passes_when_every_given_entry_has_its_card(tmp_path, monkeypatch):
    entries = tmp_path / "entries"; entries.mkdir()
    a = _write(entries, "carded", image="/images/cards/carded.png")
    b = _write(entries, "eric-self", blockquote_source="Eric Ries on LinkedIn")
    monkeypatch.setattr(bqc.sys, "argv", ["backfill-quote-cards.py", "--check", str(a), str(b)])
    assert bqc.main() == 0


def test_check_renders_nothing(tmp_path, monkeypatch):
    entries = tmp_path / "entries"; entries.mkdir()
    p = _write(entries, "needs-card")
    called = []
    monkeypatch.setattr(bqc.subprocess, "run", lambda *a, **k: called.append(a))
    monkeypatch.setattr(bqc.sys, "argv", ["backfill-quote-cards.py", "--check", str(p)])
    bqc.main()
    assert called == [] and json.loads(p.read_text())["image"] is None
