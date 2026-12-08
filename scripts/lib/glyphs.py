"""Can a font draw this text? One implementation for every card generator.

2026-12-08: the @sxicex quote card drew every Thai character as a "NO GLYPH"
box, and an audit found four more (Ukrainian, Chinese, Hebrew, Persian), some
live since August. Cards are entry images and social posts, so a box-filled
card is a public garble. Every generator checks with this before drawing.
"""

from __future__ import annotations

_NO_SUCH_CHAR = "\U0010FFFD"   # private-use; no font carries it


class Undrawable(ValueError):
    """The bundled fonts cannot draw this text; a card would show boxes."""


def uncovered(text: str, font) -> list[str]:
    """Characters this font would draw as its missing-glyph box.

    A character the font lacks renders exactly like a codepoint no font has,
    so comparing masks needs no font tables or extra dependency.
    """
    missing = font.getmask(_NO_SUCH_CHAR)
    sig = (missing.size, bytes(missing))
    out = []
    for ch in sorted(set(text)):
        if ch.isspace():
            continue
        m = font.getmask(ch)
        if (m.size, bytes(m)) == sig:
            out.append(ch)
    return out


def require_drawable(where: str, pairs) -> None:
    """Raise Undrawable if any (text, font) pair has an uncovered character."""
    bad = sorted({ch for text, font in pairs for ch in uncovered(text or "", font)})
    if bad:
        raise Undrawable(f"{where}: the card fonts cannot draw {''.join(bad)[:40]!r}")
