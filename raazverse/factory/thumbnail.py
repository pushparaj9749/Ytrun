"""Original typographic thumbnail; no scraped or unlicensed imagery."""
from pathlib import Path


def create_thumbnail(text, output, font_path=None):
    if not isinstance(text, str) or not 2 <= len(text.split()) <= 4:
        raise ValueError('thumbnail needs 2 to 4 words')
    try:
        from PIL import Image, ImageDraw, ImageFont
    except ImportError as e:
        raise RuntimeError('Pillow not installed; see requirements-media.txt') from e
    if font_path is None:
        font_path = '/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf'
    if not Path(font_path).is_file(): raise ValueError('supply a valid font path with appropriate script support')
    image = Image.new('RGB', (1280, 720), '#101B31')
    draw = ImageDraw.Draw(image)
    draw.ellipse((750, -120, 1510, 640), fill='#173E67', outline='#26A7D9', width=12)
    draw.rectangle((75, 80, 93, 640), fill='#F2B84B')
    for size in range(110, 25, -2):
        font = ImageFont.truetype(font_path, size)
        bbox = draw.multiline_textbbox((0, 0), text, font=font, spacing=10)
        if bbox[2] - bbox[0] <= 1000 and bbox[3] - bbox[1] <= 350: break
    else: raise ValueError('text cannot fit on thumbnail')
    draw.multiline_text((135, 270), text, font=font, fill='#F2B84B', spacing=10, stroke_width=1)
    out = Path(output)
    if out.suffix.lower() not in ('.png', '.jpg', '.jpeg'): raise ValueError('thumbnail must be PNG or JPEG')
    out.parent.mkdir(parents=True, exist_ok=True)
    image.save(out)
    return str(out)
