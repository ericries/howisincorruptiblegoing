// Lay out one block of text with Pango (via sharp) and write a PNG to stdout.
// Input on stdin: {"text", "font", "width", "color", "spacing"}.
//
// Pango shapes complex scripts, orders right-to-left text and falls back
// across the system's fonts per character -- the three things Pillow cannot
// do here. See scripts/lib/text_layout.py.
import sharp from 'sharp';

const chunks = [];
for await (const c of process.stdin) chunks.push(c);
const { text, font, width, color, spacing } = JSON.parse(Buffer.concat(chunks).toString('utf8'));
const esc = (s) => s.replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;');
const png = await sharp({
  text: {
    text: `<span foreground="${color}">${esc(text)}</span>`,
    font, width, spacing, rgba: true, wrap: 'word', dpi: 72,
  },
}).png().toBuffer();
process.stdout.write(png);
