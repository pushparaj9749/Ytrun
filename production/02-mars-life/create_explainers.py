"""Original animated explainers for episode 02 (Mars).

These are drawn from scratch with numpy + Pillow and piped to ffmpeg as raw frames.
They are original motion graphics, not footage: every clip carries a visible
"ORIGINAL ANIMATION" label so nothing here can be mistaken for an observation.

Output: production/02-mars-life/motion/*.mp4  (1920x1080, 24 fps, silent, h264)
"""
from __future__ import annotations

import math
import subprocess
import sys
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFont

import imageio_ffmpeg

ROOT = Path(__file__).resolve().parent
OUT = ROOT / 'motion'
FF = imageio_ffmpeg.get_ffmpeg_exe()
FONT_B = '/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf'
FONT_R = '/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf'
W, H = 1280, 720          # internal render size, upscaled at encode
FPS = 24

NAVY = (10, 16, 32)
GOLD = (242, 184, 75)
CYAN = (171, 217, 234)
RUST = (193, 68, 14)
RED = (200, 60, 50)
WHITE = (245, 247, 250)


# ---------------------------------------------------------------- helpers
def ease(p: float) -> float:
    p = max(0.0, min(1.0, p))
    return p * p * (3 - 2 * p)


def clamp(v, lo=0.0, hi=1.0):
    return max(lo, min(hi, v))


def font(size: int, bold: bool = True):
    return ImageFont.truetype(FONT_B if bold else FONT_R, size)


def grid_bg(w=W, h=H) -> np.ndarray:
    y = np.linspace(0, 1, h)[:, None]
    x = np.linspace(0, 1, w)[None, :]
    base = np.zeros((h, w, 3), dtype=np.float32)
    base[..., 0] = 10 + 12 * y + 6 * np.sin(x * 6.0) * (1 - y)
    base[..., 1] = 16 + 20 * y
    base[..., 2] = 34 + 46 * y
    # faint starfield
    rng = np.random.default_rng(7)
    ys = rng.integers(0, h, 260)
    xs = rng.integers(0, w, 260)
    mag = rng.uniform(0.15, 0.75, 260)
    for yy, xx, m in zip(ys, xs, mag):
        base[max(0, yy - 1):yy + 1, max(0, xx - 1):xx + 1] += m * 210
    return np.clip(base, 0, 255)


BG = grid_bg()


def to_img(arr: np.ndarray) -> Image.Image:
    return Image.fromarray(np.clip(arr, 0, 255).astype(np.uint8), 'RGB')


def chrome(img: Image.Image, title: str, sub: str = '', label: str = 'ORIGINAL ANIMATION'):
    """Header bar + footer label used by every explainer."""
    d = ImageDraw.Draw(img, 'RGBA')
    d.rectangle([0, 0, W, 96], fill=(10, 16, 32, 236))
    d.rectangle([0, 96, W, 101], fill=GOLD + (255,))
    d.text((44, 26), title, font=font(40), fill=WHITE)
    if sub:
        d.text((44, 68), sub, font=font(22, False), fill=CYAN)
    d.rectangle([0, H - 54, W, H], fill=(10, 16, 32, 225))
    d.text((44, H - 42), label, font=font(22), fill=GOLD)
    d.text((W - 250, H - 42), 'RAAZVERSE', font=font(22), fill=(200, 210, 230))
    return img


def emit(frame_fn, out_path: Path, seconds: float):
    n = int(round(seconds * FPS))
    cmd = [FF, '-v', 'error', '-y', '-f', 'rawvideo', '-pix_fmt', 'rgb24',
           '-s', f'{W}x{H}', '-r', str(FPS), '-i', '-', '-an',
           '-vf', 'scale=1920:1080:flags=lanczos',
           '-c:v', 'libx264', '-preset', 'veryfast', '-crf', '20',
           '-pix_fmt', 'yuv420p', '-movflags', '+faststart', str(out_path)]
    proc = subprocess.Popen(cmd, stdin=subprocess.PIPE)
    assert proc.stdin is not None
    for i in range(n):
        t = i / FPS
        img = frame_fn(t, seconds)
        proc.stdin.write(img.tobytes())
    proc.stdin.close()
    rc = proc.wait()
    if rc:
        raise RuntimeError(f'ffmpeg failed for {out_path}')
    print('  wrote', out_path.name, f'{seconds}s', flush=True)


# ---------------------------------------------------------------- 1. magnetic field
def magnetic_field(t: float, dur: float):
    a = BG.copy()
    cx, cy, r = 880, 400, 130
    yy, xx = np.mgrid[0:H, 0:W]
    dist = np.hypot(xx - cx, yy - cy)

    # atmosphere glow
    glow = np.exp(-((dist - r) / 70.0) ** 2)
    for k, c in enumerate((0.55, 0.22, 0.08)):
        a[..., k] += glow * c * 255

    # planet body: rust gradient with terminator
    inside = dist <= r
    body = np.clip((xx - (cx - r)) / (2 * r), 0, 1)
    shade = 0.35 + 0.65 * body
    tex = (np.sin(xx * 0.11) * np.cos(yy * 0.09) * 0.5 + 0.5) * 0.25 + 0.75
    for k, c in enumerate((0.72, 0.34, 0.16)):
        a[..., k] = np.where(inside, c * 255 * shade * tex, a[..., k])

    # dipole field lines: collapse at t=3.2..5.4
    die = ease((t - 3.2) / 2.2)
    strength = 1.0 - die
    img = to_img(a)
    d = ImageDraw.Draw(img, 'RGBA')
    if strength > 0.02:
        for m in range(1, 6):
            for sgn in (-1, 1):
                pts = []
                for i in range(60):
                    th = -math.pi / 2 + math.pi * i / 59
                    rr = r * (1.15 + 0.42 * m) * math.cos(th * 0.9)
                    px = cx + sgn * abs(rr) * math.cos(th * 0.55)
                    py = cy + r * 1.25 * math.sin(th) * (1 + 0.1 * m)
                    pts.append((px, py))
                alpha = int(200 * strength)
                d.line(pts, fill=CYAN + (alpha,), width=3, joint='curve')
        d.text((cx - 60, cy - 14), 'MARS', font=font(30), fill=WHITE + (int(255 * strength),))
    if die > 0.05:
        d.text((cx - 210, cy + r + 40), 'MAGNETIC FIELD BAND',
               font=font(34), fill=RED + (int(255 * die),))

    # solar wind particles (from t=5.0)
    if t > 5.0:
        wind = ease((t - 5.0) / 1.6)
        rng = np.random.default_rng(11)
        for i in range(220):
            y0 = rng.uniform(60, H - 70)
            speed = rng.uniform(300, 520)
            x = -40 + ((t - 5.0) * speed + rng.uniform(0, 1400)) % (W + 200)
            alpha = int(230 * wind)
            d.line([(x, y0), (x - 26, y0)], fill=(255, 236, 190, alpha), width=2)
        # escaping atmosphere
        esc = ease((t - 6.2) / 2.0)
        if esc > 0.02:
            for i in range(70):
                ang = rng.uniform(-2.4, -0.7)
                rr = r + 8 + ((t - 6.2) * rng.uniform(60, 130)) % 190
                px = cx + rr * math.cos(ang)
                py = cy + rr * math.sin(ang)
                d.ellipse([px - 2.5, py - 2.5, px + 2.5, py + 2.5],
                          fill=(255, 150, 90, int(220 * esc)))
            d.text((cx - 190, cy - r - 96), '100 g HAWA / SECOND',
                   font=font(32), fill=(255, 170, 110, int(255 * esc)))
    # timeline caption
    if t < 3.2:
        d.text((60, 150), '4.2 BILLION SAAL PEHLE', font=font(30), fill=GOLD)
    return chrome(img, 'MARS KA MAGNETIC FIELD', 'Suraj ki hawa aur ek chhota grah')


# ---------------------------------------------------------------- 2. delta deposition
def delta_deposition(t: float, dur: float):
    a = BG.copy()
    img = to_img(a)
    d = ImageDraw.Draw(img, 'RGBA')
    base_y = 470
    # sky / water split
    d.rectangle([0, base_y, W, H], fill=(12, 46, 78, 255))          # lake
    d.rectangle([0, 0, W, base_y], fill=(16, 22, 40, 0))
    # land slope on the left
    d.polygon([(0, base_y - 90), (430, base_y - 6), (430, base_y + 4), (0, base_y + 4)],
              fill=(126, 84, 52, 255))
    d.polygon([(0, base_y - 90), (430, base_y - 6), (430, base_y - 20), (0, base_y - 112)],
              fill=(96, 62, 38, 255))
    # water surface line
    d.line([(430, base_y - 6), (W, base_y - 6)], fill=(120, 190, 230, 200), width=3)

    p = clamp(t / (dur - 1.0))
    lake_floor = base_y + 235
    d.rectangle([430, base_y - 6, W, lake_floor], fill=(14, 52, 86, 255))
    d.line([(430, lake_floor), (W, lake_floor)], fill=(30, 74, 110, 255), width=4)

    # delta grows outward as one wedge, with clinoform (foreset) layers inside
    steps = 8
    for s in range(steps):
        grow = ease((p - s * 0.085) / 0.22)
        if grow <= 0:
            continue
        x_end = 430 + (s + grow) * 74
        top = base_y - 8
        d.polygon([(430, top), (x_end, top), (x_end + 46, lake_floor), (430, lake_floor)],
                  fill=(158 + s * 5, 110 + s * 4, 66, 205))
        # foreset: sloping layers from the topset edge down into the lake
        for k in range(1, 6):
            f = k / 6.0
            fx_top = 430 + (x_end - 430) * f
            fx_bot = fx_top + (lake_floor - top) * 0.30
            d.line([(fx_top, top), (min(fx_bot, x_end + 46), lake_floor)],
                   fill=(70, 46, 28, 150), width=2)
    # river carrying sediment
    if t > 0.4:
        rng = np.random.default_rng(3)
        for i in range(60):
            prog = ((t * 0.9 + rng.uniform(0, 1)) % 1.0)
            px = 40 + prog * 400
            py = base_y - 96 + prog * 88
            d.ellipse([px - 3, py - 3, px + 3, py + 3], fill=(226, 232, 240, 190))
    d.text((60, 150), 'NADI  ->  JEHEEL', font=font(32), fill=GOLD)
    if p > 0.55:
        al = int(255 * ease((p - 0.55) / 0.3))
        d.text((W - 520, 160), 'MITTEE WAHIN BAITHTI HAI', font=font(30), fill=CYAN + (al,))
    return chrome(img, 'DELTA KAISE BANTA HAI', 'Jezero ka purana nadi-sistema')


# ---------------------------------------------------------------- 3. leopard spots / redox fronts
def leopard_spots(t: float, dur: float):
    p = clamp(t / (dur - 0.5))
    # rust-red mudstone texture
    rng = np.random.default_rng(21)
    yy, xx = np.mgrid[0:H, 0:W].astype(np.float32)
    noise = (np.sin(xx * 0.35) * np.sin(yy * 0.27) * 0.5 +
             np.sin(xx * 0.9 + yy * 0.6) * 0.25 + 0.5)
    a = np.zeros((H, W, 3), dtype=np.float32)
    a[..., 0] = 150 + 46 * noise
    a[..., 1] = 62 + 22 * noise
    a[..., 2] = 34 + 14 * noise
    img = to_img(a)
    d = ImageDraw.Draw(img, 'RGBA')

    # white calcium sulfate veins
    for i, (x0, y0, ang, ln) in enumerate([(180, 120, 0.5, 420), (760, 60, -0.35, 520),
                                           (1080, 300, 1.1, 380), (420, 430, 0.15, 460)]):
        x1 = x0 + ln * math.cos(ang)
        y1 = y0 + ln * math.sin(ang)
        d.line([(x0, y0), (x1, y1)], fill=(238, 234, 226, 235), width=16)
        d.line([(x0, y0), (x1, y1)], fill=(206, 202, 194, 200), width=5)

    # reaction fronts growing
    spots = [(300, 250, 46), (520, 180, 34), (660, 330, 52), (880, 220, 38),
             (1000, 420, 44), (430, 520, 40), (720, 520, 36), (250, 460, 30),
             (940, 560, 42), (580, 420, 28)]
    for i, (sx, sy, rad) in enumerate(spots):
        grow = ease((p - 0.12 - i * 0.045) / 0.26)
        if grow <= 0:
            continue
        r = rad * grow
        d.ellipse([sx - r, sy - r, sx + r, sy + r], fill=(232, 226, 214, 235))
        ring = max(2, r * 0.34)
        d.ellipse([sx - r, sy - r, sx + r, sy + r], outline=(24, 20, 18, 240), width=int(ring))
        core = r * 0.42
        d.ellipse([sx - core, sy - core, sx + core, sy + core], fill=(30, 26, 24, 225))
    if p > 0.72:
        al = int(255 * ease((p - 0.72) / 0.24))
        d.text((60, 150), '"CHEETAH KE DHABBE"', font=font(34), fill=GOLD + (al,))
        d.text((W - 560, 150), 'VIVIANITE + GREIGITE', font=font(28), fill=CYAN + (al,))
    return chrome(img, 'REDOX REACTION FRONTS', 'Millimetre scale — isse bada karke dikhaya gaya hai')


# ---------------------------------------------------------------- 4. radar cross-section
def radar_section(t: float, dur: float):
    a = BG.copy()
    img = to_img(a)
    d = ImageDraw.Draw(img, 'RGBA')
    surf = 300
    d.rectangle([0, surf, W, H], fill=(38, 30, 26, 255))
    # surface regolith texture
    rng = np.random.default_rng(5)
    for i in range(500):
        x = rng.uniform(0, W)
        y = rng.uniform(surf, H)
        v = rng.uniform(0.5, 1.0)
        d.point((x, y), fill=(int(120 * v), int(88 * v), int(64 * v), 255))
    d.line([(0, surf), (W, surf)], fill=(226, 190, 140, 255), width=4)

    p = clamp(t / dur)
    # rover marker drives right
    rx = 90 + p * (W - 220)
    d.rectangle([rx - 34, surf - 30, rx + 34, surf - 6], fill=(210, 214, 220, 255))
    d.rectangle([rx - 44, surf - 46, rx + 44, surf - 30], fill=(150, 158, 170, 255))
    for wx in (rx - 26, rx + 26):
        d.ellipse([wx - 9, surf - 16, wx + 9, surf + 2], fill=(40, 40, 46, 255))
    d.line([(rx, surf - 46), (rx, surf - 96)], fill=(230, 232, 236, 255), width=4)

    # radar pulse arcs
    for k in range(3):
        ph = (t * 1.6 + k / 3.0) % 1.0
        rr = 30 + ph * 300
        alpha = int(200 * (1 - ph))
        d.arc([rx - rr, surf - rr + 10, rx + rr, surf + rr + 10], 20, 160,
              fill=(171, 217, 234, alpha), width=4)

    # clinoform layers appear progressively with depth
    reveal = ease(p / 0.85)
    for i in range(9):
        y0 = surf + 26 + i * 42
        if (y0 - surf) / (H - surf) > reveal + 0.06:
            continue
        dip = 4 + i * 1.2
        pts = [(60 + j * 60, y0 + (j * 60) * math.tan(math.radians(dip)) * 0.25)
               for j in range(20)]
        d.line(pts, fill=(226, 178, 96, 205), width=4)
        d.line([(x, y + 14) for x, y in pts], fill=(140, 96, 58, 170), width=3)
    # depth counter
    depth = int(35 * reveal)
    d.text((W - 470, 150), f'GEHRAAI  {depth} m', font=font(38), fill=GOLD)
    d.text((W - 470, 200), '35 m TAK NEECHE', font=font(26, False), fill=CYAN)
    if p > 0.8:
        al = int(255 * ease((p - 0.8) / 0.18))
        d.text((60, 150), 'DAFAN DELTA MILA', font=font(36), fill=(255, 220, 150, al))
    return chrome(img, 'RIMFAX — GROUND RADAR', 'Cross-section reconstruction')


# ---------------------------------------------------------------- 5. CoLD confidence ladder
def cold_scale(t: float, dur: float):
    a = BG.copy()
    img = to_img(a)
    d = ImageDraw.Draw(img, 'RGBA')
    labels = ['Kadam 1   Possible signal', 'Kadam 2   Signal detected',
              'Kadam 3   Non-biological ruled out', 'Kadam 4   Biology likely',
              'Kadam 5   Biology confirmed', 'Kadam 6   Independent confirmation',
              'Kadam 7   Life on Mars established']
    x0, bar_w, row = 130, 640, 52
    lit = ease((t - 0.7) / 0.7)
    for i, lab in enumerate(labels):
        y = 196 + i * row
        if i == 0 and lit > 0.01:
            d.rectangle([x0 - 12, y - 4, x0 - 12 + (bar_w + 24) * lit, y + 36],
                        fill=(242, 184, 75, int(235 * lit)))
            col = (14, 20, 38, int(255 * lit))
        else:
            d.rectangle([x0 - 8, y + 2, x0 + 20, y + 30], fill=(40, 52, 78, 190))
            col = (150, 162, 186)
        d.text((x0 + 34, y + 2), lab, font=font(26), fill=col)
        if i == 0 and lit > 0.6:
            d.ellipse([x0 + bar_w * lit + 2, y + 8, x0 + bar_w * lit + 26, y + 32],
                      fill=GOLD + (int(255 * ease((lit - 0.6) / 0.4)),))
    p = ease((t - 1.5) / 1.1)
    if p > 0:
        d.text((x0 - 12, 572), 'JINDAGI MILNE KI PEHCHAAN ABHI NAHI HUI',
               font=font(30), fill=(255, 190, 150, int(255 * p)))
        d.text((x0 - 12, 612), 'NASA COLD SCALE — ABHI SIRF KADAM 1',
               font=font(30), fill=(242, 184, 75, int(255 * p)))
    return chrome(img, 'KITNA PAKKA HAI YE ISHARA?', 'Confidence of Life Detection scale')


# ---------------------------------------------------------------- main
EXPLAINERS = [
    ('magnetic-field', magnetic_field, 12.0),
    ('delta-deposition', delta_deposition, 11.0),
    ('leopard-spots', leopard_spots, 10.0),
    ('radar-section', radar_section, 12.0),
    ('cold-scale', cold_scale, 9.0),
]


def main() -> int:
    only = set(sys.argv[1:])
    OUT.mkdir(parents=True, exist_ok=True)
    for name, fn, secs in EXPLAINERS:
        if only and name not in only:
            continue
        print(f'[explainer] {name}', flush=True)
        emit(fn, OUT / f'{name}.mp4', secs)
    return 0


if __name__ == '__main__':
    sys.exit(main())
