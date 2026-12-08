"""Text the bundled Latin fonts cannot draw goes through a real layout engine.

2026-12-08: cards drew Thai, Hebrew, Persian, Chinese and Ukrainian as boxes,
then were made to refuse them. Pillow here has no shaping (raqm is off), so it
cannot join Arabic letters or order right-to-left text even with the right
font. Pango, via sharp, does both and falls back across the system's fonts.
"""
from PIL import Image

from lib.text_layout import fit_text_block, is_rtl, text_block


def _ink_columns(img: Image.Image) -> list[int]:
    alpha = img.getchannel("A")
    w, h = alpha.size
    px = alpha.load()
    return [x for x in range(w) if any(px[x, y] > 64 for y in range(h))]


def test_rtl_is_the_first_strong_character():
    assert is_rtl("מה קורה לארגון אחרי שהוא מצליח?")
    assert is_rtl("اریک ریس در کتاب Incorruptible")
    assert is_rtl("“מה קורה")
    assert not is_rtl("Beyond Belief เป็น Top")
    assert not is_rtl("Eric Ries אמר")
    assert not is_rtl("2026 ✓")


def test_thai_is_drawn_as_glyphs_not_boxes():
    thai = text_block("ความเชื่อไม่เหมือนศรัทธา", family="Georgia Italic", size=40,
                      width=1000, color=(26, 30, 58))
    boxes = text_block("\U0010FFFD" * 8, family="Georgia Italic", size=40,
                       width=1000, color=(26, 30, 58))
    assert thai.mode == "RGBA" and _ink_columns(thai)
    assert thai.tobytes() != boxes.tobytes()


def test_a_short_last_line_of_hebrew_sits_at_the_right():
    text = "מה קורה לארגון אחרי שהוא מצליח מאוד ומה קורה אחר כך לכולם " * 2 + "סוף"
    img = text_block(text, family="Georgia Italic", size=40, width=600, color=(0, 0, 0))
    last = img.crop((0, img.height - 45, img.width, img.height))
    cols = _ink_columns(last)
    assert cols and min(cols) > img.width // 2, "RTL lines must align right"


def test_fit_text_block_stays_inside_its_box():
    long = "ความเชื่อไม่เหมือนศรัทธา ความเชื่อเปลี่ยนได้ถ้ามี Evidences " * 30
    img = fit_text_block(long, family="Georgia Italic", sizes=(62, 50, 40, 30, 24),
                         width=900, max_height=300, color=(0, 0, 0))
    assert img.height <= 300
    assert img.width <= 900


def test_fit_text_block_prefers_the_largest_size_that_fits():
    small = fit_text_block("שלום", family="Georgia Italic", sizes=(80, 40),
                           width=900, max_height=400, color=(0, 0, 0))
    assert small.height > 60


def test_fit_text_block_trims_unspaced_chinese():
    long = "公司越成功就越容易变成资本提取价值的对象" * 40
    img = fit_text_block(long, family="Georgia Italic", sizes=(40, 30),
                         width=600, max_height=200, color=(0, 0, 0))
    assert img.height <= 200


# Hebrew came out slanted: asking for an italic made Pango fake an oblique for a
# script that has no italic. Only Latin, Greek and Cyrillic have real italics.
def test_italic_only_for_scripts_that_have_italics():
    from lib.text_layout import quote_family
    assert quote_family("Влітку 1975 року", "Georgia") == "Georgia Italic"
    assert quote_family("Purpose is a structure", "Georgia") == "Georgia Italic"
    assert quote_family("מה קורה Eric Ries", "Georgia") == "Georgia"
    assert quote_family("اریک ریس", "Georgia") == "Georgia"
    assert quote_family("ความเชื่อ Top", "Georgia") == "Georgia"
    assert quote_family("这时候 Eric Ries", "Georgia") == "Georgia"
