"""Compose the episode 02 thumbnail: AI-generated art plus a crisp headline overlay.

The artwork in `thumbnail-art.png` is genuinely AI-generated (see quality-report.md).
The headline is composited here with a real font because generated images garble text;
the result is still a single 1280x720 image.
"""
from __future__ import annotations

from pathlib import Path

from PIL import Image, ImageDraw, ImageFont, ImageOps

ROOT = Path(__file__).resolve().parent
SRC = ROOT / 'thumbnail-art.png'
OUT = ROOT / 'thumbnail.jpg'
W, H = 1280, 720
FONT_B = '/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf'
GOLD = (242, 184, 75)
WHITE = (250, 250, 252)


def main() -> int:
    img = ImageOps.fit(Image.open(SRC).convert('RGB'), (W, H),
                       method=Image.Resampling.LANCZOS)
    # darken the left third so the headline stays legible over the busy artwork
    shade = Image.new('L', (W, H), 0)
    d0 = ImageDraw.Draw(shade)
    for x in range(int(W * 0.62)):
        v = int(150 * (1 - x / (W * 0.62)) ** 1.5)
        d0.line([(x, 0), (x, H)], fill=v)
    img = Image.composite(Image.new('RGB', (W, H), (8, 12, 26)), img, shade)

    d = ImageDraw.Draw(img)
    f_small = ImageFont.truetype(FONT_B, 58)
    f_big = ImageFont.truetype(FONT_B, 96)
    x = 46
    y = 190
    for text, fnt, fill in (('MARS PAR', f_small, GOLD), ('ZINDAGI?', f_big, WHITE)):
        # hard shadow for separation from the artwork
        d.text((x + 5, y + 5), text, font=fnt, fill=(0, 0, 0))
        d.text((x, y), text, font=fnt, fill=fill)
        y += fnt.size + 14
    # small honest qualifier, so the thumbnail cannot overstate the finding
    f_tag = ImageFont.truetype(FONT_B, 30)
    tag = 'POTENTIAL BIOSIGNATURE'
    tw = d.textbbox((0, 0), tag, font=f_tag)[2]
    d.rectangle([x - 12, y + 6, x + tw + 12, y + 50], fill=(176, 42, 28))
    d.text((x, y + 12), tag, font=f_tag, fill=(255, 240, 230))

    img.save(OUT, quality=92)
    print(OUT, img.size, OUT.stat().st_size, 'bytes')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
