# Cards drew boxes for non-Latin quotes

**Date:** 2026-12-08
**Found by:** Eric, who opened the @sxicex entry and asked why it was garbled.

## What happened

The entry's page text was correct, UTF-8 Thai. Its **quote card**, the PNG
used as the entry's image *and* its social share preview, drew every Thai
character, and the 📕 emoji, as a "NO GLYPH" box. The card font, Cormorant
Garamond, carries Latin only.

An audit of every generated card found **five** drawing boxes:

| entry | script | live since |
|---|---|---|
| Zakharchenko (Goodreads) | Ukrainian (Cyrillic) | 2026-08-17 |
| Dott Chen | Chinese | 2026-08-19 |
| Or Manor | Hebrew | 2026-08-21 |
| Fesharaki | Persian (Arabic script) | 2026-10-20 |
| @sxicex | Thai | 2026-12-02 |

## Five whys

**1. Why boxes?** The generator draws any text in a Latin-only font, and
Pillow draws the font's missing-glyph box for anything it lacks, without
raising.

**2. Why was that not checked?** `strip_emoji` was written for one case of
the class, emoji drawn as tofu. Its docstring says exactly that. The check
was written around the symptom seen, not the class: *characters the font
lacks*.

**3. Why did four survive for months?** Nothing looks at a card once it is
generated. Lint checks that the PNG exists and is valid, and since
2026-12-07 that its bytes match its extension. A valid PNG of boxes passes
every one of those checks.

**4. Why was it found by Eric, not a check?** Same class as every postmortem
this week: the gate verified the file, not what it shows. The image was
checked as a file, never as a rendering of its text.

**5. Why does the system allow that?** Non-English reactions were welcomed
as international reach (Hebrew, Persian and Chinese entries were shipped on
purpose), while the rendering pipeline was built for English. Each new script
was a new capability nobody tested the pipeline against.

## Prevention, proportional at each level

| why | prevention | kind | status |
|---|---|---|---|
| 1 — the instances | All five fixed. Dott Chen and Fesharaki now use their face photos. Zakharchenko gets his Goodreads headshot, checked by eye. @sxicex and Or Manor get no image: the @sxicex avatar is a text graphic, not a person, and Or Manor's avatar is in no archive. Their pages fall back to the site cover. The five box-filled PNGs are removed. | fix | shipped |
| 2 — a check for the symptom, not the class | `lib/glyphs.py`: `uncovered(text, font)` compares each character's mask with that of a codepoint no font carries, so a missing glyph is detected without font tables or a new dependency. `require_drawable()` raises `Undrawable`. Tests cover Latin, Thai, and a render that must leave no file. | make impossible | shipped |
| 3 — nothing checked a generated card | `generate-quote-card` and `generate_ig_card` (posted publicly by the cross-posting tooling) both refuse **before drawing**. The batch card job and the comment-card run skip an undrawable entry and keep going, where `check=True` would have crashed them. All are tested. | fail loudly | shipped |
| 4 — the file was checked, not the picture | The audit that found the five uses the same function, and it runs again on every card at generation time. | make visible | shipped |
| 5 — international entries outran the pipeline | A non-Latin quote now gets no card rather than a broken one. The **AMA carousel** draws only Eric's own English answers and is left unchecked. Drawing non-Latin cards *correctly* (a Noto font per script, plus right-to-left shaping for Hebrew and Persian) is a real feature, offered to Eric rather than done unasked. | — | declined |

## Open items

- Whether to make non-Latin cards render properly (Noto fonts plus
  right-to-left shaping), or keep refusing them. Eric's call.
