"""Compose a YouTube thumbnail: genuinely AI-generated art plus a crisp 2-4 word headline.

    python scripts/make_thumbnail.py --art production/<ep>/thumbnail-art.png \
        --out production/<ep>/thumbnail.jpg --line1 "VOYAGER 1" --line2 "CHUP HAI" \
        --tag "SILENT SINCE 14 NOV"

The artwork must come from an image generator (recorded in the episode's asset-rights.md);
the headline is composited here with a real font because generated images garble text.
Layout follows the house style of episode 02: left third darkened for legibility, a small
gold line over a large white line, and an honest status strip under them.
"""
from __future__ import annotations

import argparse
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont, ImageOps

W, H = 1280, 720
FONT_B = '/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf'
FALLBACK = Path(__file__).resolve().parent.parent / 'production' / '01-m87-black-hole' / 'fonts' / 'NotoSansDevanagari-Bold.ttf'
GOLD = (242, 184, 75)
WHITE = (250, 250, 252)


def font(size: int):
    try:
        return ImageFont.truetype(FONT_B, size)
    except OSError:
        return ImageFont.truetype(str(FALLBACK), size)


def fit(text: str, size: int, max_w: int) -> ImageFont.FreeTypeFont:
    while size > 24:
        f = font(size)
        if f.getlength(text) <= max_w:
            return f
        size -= 4
    return font(size)


def compose(art: Path, out: Path, line1: str, line2: str = '', tag: str = '') -> Path:
    img = ImageOps.fit(Image.open(art).convert('RGB'), (W, H), method=Image.Resampling.LANCZOS)
    shade = Image.new('L', (W, H), 0)
    d0 = ImageDraw.Draw(shade)
    for x in range(int(W * 0.62)):
        v = int(150 * (1 - x / (W * 0.62)) ** 1.5)
        d0.line([(x, 0), (x, H)], fill=v)
    img = Image.composite(Image.new('RGB', (W, H), (8, 12, 26)), img, shade)
    d = ImageDraw.Draw(img)
    x, y = 46, 150 if (line2 and tag) else 230
    rows = []
    if line2:
        rows.append((line1, fit(line1, 58, 560), GOLD))
        rows.append((line2, fit(line2, 104, 600), WHITE))
    else:
        rows.append((line1, fit(line1, 96, 600), WHITE))
    for text, fnt, fill in rows:
        d.text((x + 5, y + 5), text, font=fnt, fill=(0, 0, 0))      # hard shadow
        d.text((x, y), text, font=fnt, fill=fill)
        y += fnt.size + 14
    if tag:
        f_tag = fit(tag, 30, 560)
        tw = int(f_tag.getlength(tag))
        d.rectangle([x - 12, y + 6, x + tw + 12, y + 50], fill=(176, 42, 28))
        d.text((x, y + 12), tag, font=f_tag, fill=(255, 240, 230))
    out.parent.mkdir(parents=True, exist_ok=True)
    img.save(out, quality=92)
    print(out, img.size, out.stat().st_size, 'bytes')
    return out


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument('--art', required=True)
    ap.add_argument('--out', required=True)
    ap.add_argument('--line1', required=True)
    ap.add_argument('--line2', default='')
    ap.add_argument('--tag', default='')
    a = ap.parse_args()
    compose(Path(a.art), Path(a.out), a.line1, a.line2, a.tag)
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
