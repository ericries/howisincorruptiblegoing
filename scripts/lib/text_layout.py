"""Draw text the bundled Latin fonts cannot: shaped, bidi-ordered, with fallback.

2026-12-08: quote cards drew Thai, Hebrew, Persian, Chinese and Ukrainian as
"NO GLYPH" boxes. Two things were missing, and a font file fixes only one:

- coverage: a font for each script, and
- layout: Arabic letters joined, right-to-left lines ordered and aligned.

Pillow here has no layout engine (raqm is off), so it gets the second wrong
even with the right font. Pango does both, the same way a browser does: it
shapes with HarfBuzz and falls back across the operating system's fonts one
character at a time. sharp, already a repo dependency, carries Pango, so
nothing is vendored or installed.

Cards use this only where `glyphs.uncovered()` says the Latin faces fall short,
so every Latin card is drawn exactly as before.
"""

from __future__ import annotations

import io
import json
import os
import shutil
import subprocess
import unicodedata
from pathlib import Path

from lib import repo_python
repo_python.ensure()   # no-op for callers already on ./.venv
from PIL import Image  # noqa: E402

from lib.glyphs import Undrawable  # noqa: E402

ROOT = Path(__file__).resolve().parents[2]
_HELPER = Path(__file__).resolve().parent / "render_text.mjs"
# CLAUDE.md: the system node is too old for the repo; this is the one it names.
_NODE_CANDIDATES = (os.environ.get("NODE"), "/opt/homebrew/opt/node@23/bin/node", shutil.which("node"))


def _node() -> str:
    for c in _NODE_CANDIDATES:
        if c and Path(c).exists():
            return c
    raise Undrawable("no node binary to run the text layout helper")


def is_rtl(text: str) -> bool:
    """Base direction by the first strong character, as the bidi algorithm does."""
    for ch in text:
        kind = unicodedata.bidirectional(ch)
        if kind == "L":
            return False
        if kind in ("R", "AL"):
            return True
    return False


def _hex(color) -> str:
    return "#{:02x}{:02x}{:02x}".format(*color[:3])


def text_block(text: str, *, family: str, size: int, width: int, color,
               line_ratio: float = 1.35) -> Image.Image:
    """One wrapped block, RGBA, cropped to its layout. RTL paragraphs align right."""
    payload = {"text": text, "font": f"{family} {size}", "width": int(width),
               "color": _hex(color), "spacing": max(0, int(size * (line_ratio - 1.15)))}
    try:
        out = subprocess.run([_node(), str(_HELPER)], input=json.dumps(payload).encode(),
                             capture_output=True, check=True, cwd=ROOT, timeout=60)
    except (subprocess.CalledProcessError, subprocess.TimeoutExpired, OSError) as e:
        detail = getattr(e, "stderr", b"") or b""
        raise Undrawable(f"text layout failed: {detail.decode(errors='replace')[-300:]}") from e
    return Image.open(io.BytesIO(out.stdout)).convert("RGBA")


def fit_text_block(text: str, *, family: str, sizes, width: int, max_height: int, color,
                   line_ratio: float = 1.35) -> Image.Image:
    """The largest size in `sizes` whose block fits; else trim the tail with an ellipsis."""
    for size in sizes:
        img = text_block(text, family=family, size=size, width=width, color=color, line_ratio=line_ratio)
        if img.height <= max_height:
            return img
    # Chinese and Thai rarely put spaces between words: trim by character there.
    spaced = len(text.split()) > 3
    units, sep = (text.split(), " ") if spaced else (list(text), "")
    while len(units) > 1:
        units = units[: max(1, int(len(units) * 0.85))]
        trimmed = sep.join(units).rstrip(",;:—- ") + "…"
        img = text_block(trimmed, family=family, size=size, width=width, color=color, line_ratio=line_ratio)
        if img.height <= max_height:
            return img
    return img.crop((0, 0, img.width, min(img.height, max_height)))


_ITALIC_SCRIPTS = ("LATIN", "GREEK", "CYRILLIC")


def quote_family(text: str, family: str) -> str:
    """`family` in italic only if every letter is from a script with real italics.

    Asked for an italic, Pango slants Hebrew, Arabic or Thai faces that have
    none -- a fake oblique no typesetter would use. Mixed text stays upright
    so its Latin words match the rest of the line.
    """
    for ch in text:
        if ch.isalpha() and not unicodedata.name(ch, "").startswith(_ITALIC_SCRIPTS):
            return family
    return f"{family} Italic"
