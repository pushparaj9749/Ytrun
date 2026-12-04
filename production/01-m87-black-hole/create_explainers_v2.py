"""Second-generation original animated explainers for the M87 episode (1080p, silent).

All imagery is drawn programmatically: no stock, no external assets. Each clip is
12 s at 24 fps, labelled CONCEPTUAL / NOT TO SCALE. Rendered by piping raw frames
into the imageio-ffmpeg binary.
"""
import math
import random
import subprocess
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

import imageio_ffmpeg

ROOT = Path(__file__).resolve().parent
OUT = ROOT / 'motion'
FF = imageio_ffmpeg.get_ffmpeg_exe()
W, H, FPS, DUR = 1920, 1080, 24, 12
N = FPS * DUR
FONT = '/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf'
BG = (13, 22, 38)
GRID = (21, 38, 63)
GOLD = (242, 184, 75)
BLUE = (38, 167, 217)
PALE = (181, 218, 233)
WHITE = (255, 255, 255)


def font(size):
    return ImageFont.truetype(FONT, size)


def clamp(x, a=0.0, b=1.0):
    return max(a, min(b, x))


def ease(p):
    p = clamp(p)
    return p * p * (3 - 2 * p)


def ramp(t, t0, d):
    return ease((t - t0) / d)


def base(seed=7, stars=140):
    img = Image.new('RGB', (W, H), BG)
    d = ImageDraw.Draw(img)
    for x in range(0, W, 96):
        d.line([(x, 0), (x, H)], fill=GRID, width=1)
    for y in range(0, H, 96):
        d.line([(0, y), (W, y)], fill=GRID, width=1)
    rng = random.Random(seed)
    for _ in range(stars):
        x, y = rng.randrange(W), rng.randrange(H)
        a = rng.random()
        c = (int(120 + 100 * a), int(130 + 100 * a), int(150 + 100 * a))
        d.point((x, y), fill=c)
        if a > 0.92:
            d.ellipse((x - 1, y - 1, x + 1, y + 1), fill=c)
    return img


def header(d, title, t, sub='RAAZVERSE  /  SCIENCE EXPLAINED'):
    d.text((72, 52), sub, font=font(30), fill=BLUE)
    d.text((72, 96), title, font=font(56), fill=WHITE)


def footer(d):
    d.text((72, H - 64), 'CONCEPTUAL ANIMATION  /  NOT TO SCALE', font=font(26), fill=(130, 150, 170))


def glow(overlay, x, y, r, color, alpha=90, steps=6):
    d = ImageDraw.Draw(overlay)
    for i in range(steps, 0, -1):
        rr = r * i / steps
        a = int(alpha * (1 - i / steps) + 12)
        d.ellipse((x - rr, y - rr, x + rr, y + rr), fill=color + (a,))


def label(d, xy, s, t, t0, size=32, color=WHITE, d_in=0.5):
    a = ramp(t, t0, d_in)
    if a <= 0:
        return
    c = tuple(int(BG[i] + (color[i] - BG[i]) * a) for i in range(3))
    d.text(xy, s, font=font(size), fill=c)


def finish(frames, name):
    out = OUT / name
    proc = subprocess.Popen(
        [FF, '-v', 'error', '-y', '-f', 'rawvideo', '-pix_fmt', 'rgb24', '-s', f'{W}x{H}',
         '-r', str(FPS), '-i', '-', '-an', '-c:v', 'libx264', '-preset', 'veryfast',
         '-crf', '20', '-pix_fmt', 'yuv420p', str(out)],
        stdin=subprocess.PIPE)
    for frame in frames:
        proc.stdin.write(frame.tobytes())
    proc.stdin.close()
    proc.wait()
    if proc.returncode:
        raise RuntimeError('encode failed: ' + name)
    print(out, flush=True)


# ---------------------------------------------------------------- animations

def accretion_disk():
    bg = base(11)
    rng = random.Random(3)
    parts = [(rng.random() * 6.28, 155 + rng.random() ** 1.5 * 290,
              1.7 / (0.6 + rng.random()), rng.random()) for _ in range(230)]
    bands = [(160, 18, 1.0), (205, 16, 0.85), (255, 15, 0.7), (310, 14, 0.55),
             (370, 12, 0.42), (430, 10, 0.3)]

    def frame(t):
        img = bg.copy()
        ov = Image.new('RGBA', (W, H), (0, 0, 0, 0))
        glow(ov, 960, 560, 230, (255, 120, 30), alpha=70, steps=8)
        d = ImageDraw.Draw(ov)
        for rad, wdt, heat in bands:
            box = (960 - rad, 560 - rad * 0.30, 960 + rad, 560 + rad * 0.30)
            d.arc(box, 90, 270, fill=(255, int(120 + 90 * heat), 50, int(150 + 90 * heat)), width=wdt)
            d.arc(box, 270, 360, fill=(190, int(60 + 50 * heat), 35, int(110 + 70 * heat)), width=wdt)
            d.arc(box, 0, 90, fill=(190, int(60 + 50 * heat), 35, int(110 + 70 * heat)), width=wdt)
            d.arc((960 - rad * 0.82, 560 - rad * 0.60 - rad * 0.20, 960 + rad * 0.82,
                   560 - rad * 0.60 + rad * 0.20), 180, 360,
                  fill=(255, int(170 + 60 * heat), 90, 190), width=max(4, wdt - 10))
        for a0, rad, sp, j in parts:
            a = a0 + t * sp
            x = 960 + math.cos(a) * rad
            y = 560 + math.sin(a) * rad * 0.30
            side = clamp(0.5 + 0.5 * math.cos(a))
            heat = clamp(1.25 - rad / 470)
            r = 3 + 4 * heat * (0.4 + side)
            col = (255, int(120 + 110 * side * heat + 40), int(40 + 80 * side), 255)
            d.ellipse((x - r, y - r, x + r, y + r), fill=col)
        d.ellipse((960 - 132, 560 - 132, 960 + 132, 560 + 132), outline=(255, 220, 150, 235), width=3)
        img = Image.alpha_composite(img.convert('RGBA'), ov).convert('RGB')
        d = ImageDraw.Draw(img)
        d.ellipse((960 - 118, 560 - 118, 960 + 118, 560 + 118), fill=(5, 6, 10))
        d.ellipse((960 - 118, 560 - 118, 960 + 118, 560 + 118), outline=(255, 180, 80), width=4)
        header(d, 'HOT GAS, EXTREME PHYSICS', t)
        label(d, (240, 190), 'GAS ORBITS AT NEAR LIGHT-SPEED', t, 1.2, 34, GOLD)
        label(d, (240, 240), 'ONE SIDE APPEARS BRIGHTER', t, 2.6, 30, PALE)
        label(d, (1300, 890), 'DOPPLER BEAMING', t, 4.0, 32, BLUE)
        footer(d)
        return img
    return frame


def light_bending():
    bg = base(23, stars=200)
    cx, cy, hr = 1060, 540, 95
    rays = [-250, -170, -95, -42, 42, 95, 170, 250]

    def path(b):
        amp = min(250.0, 9000 / abs(b))
        pts = []
        for i in range(49):
            x = 100 + i * (1740 / 48)
            defl = amp * math.exp(-((x - cx) / 500) ** 2)
            pts.append((x, cy + b * 0.9 + (1 if b > 0 else -1) * defl))
        return pts

    def frame(t):
        img = bg.copy()
        ov = Image.new('RGBA', (W, H), (0, 0, 0, 0))
        glow(ov, cx, cy, 210, (255, 150, 60), alpha=80, steps=8)
        d = ImageDraw.Draw(ov)
        for b in rays:
            pts = path(b)
            p = ramp(t, 0.3 + abs(b) / 1100, 5.0)
            if p <= 0:
                continue
            n = max(2, int(len(pts) * p))
            for i in range(1, n):
                a = int(210 * (i / n))
                d.line([pts[i - 1], pts[i]], fill=(130, 205, 255, a), width=3)
        for rr in range(139, 146, 6):
            d.ellipse((cx - rr, cy - rr, cx + rr, cy + rr), outline=(255, 200, 120, 130), width=2)
        glow(ov, 70, cy, 46, (255, 240, 200), alpha=220, steps=5)
        img = Image.alpha_composite(img.convert('RGBA'), ov).convert('RGB')
        d = ImageDraw.Draw(img)
        d.ellipse((cx - hr, cy - hr, cx + hr, cy + hr), fill=(5, 6, 10))
        d.ellipse((cx - hr, cy - hr, cx + hr, cy + hr), outline=(255, 180, 80), width=4)
        d.text((40, cy - 96), 'DISTANT', font=font(26), fill=PALE)
        d.text((40, cy - 64), 'STAR', font=font(26), fill=PALE)
        header(d, 'GRAVITY BENDS THE LIGHT ITSELF', t)
        label(d, (150, 900), 'STRONGER BEND NEARER THE HOLE', t, 5.5, 32, GOLD)
        label(d, (1230, 820), 'PHOTON SPHERE', t, 7.0, 30, BLUE)
        footer(d)
        return img
    return frame


def interferometry():
    bg = base(31)

    def frame(t):
        img = bg.copy()
        d = ImageDraw.Draw(img)
        d.ellipse((-500, 1080 - 260, 2420, 3080), fill=(16, 30, 52))
        d.arc((-500, 1080 - 260, 2420, 3080), 180, 360, fill=BLUE, width=4)
        for wx in range(0, 24, 2):
            y = 120 + ((wx * 42 + t * 90) % 620)
            for x0 in range(140, 1800, 60):
                d.line([(x0, y), (x0 + 26, y)], fill=(70, 110, 150), width=2)
        dishes = [(620, 812), (1300, 812)]
        for i, (x, y) in enumerate(dishes):
            d.rectangle((x - 5, y, x + 5, y + 60), fill=PALE)
            d.arc((x - 70, y - 78, x + 70, y + 52), 200, 340, fill=WHITE, width=6)
            ph = (t * 2.2 + i * 1.1) % 1
            for k in range(4):
                yy = y - 10 + k * 26
                d.line([(x + (14 if k % 2 else -14), yy), (960, 985)], fill=(90, 160, 200), width=2)
            d.ellipse((x - 8, y - 96 - 4, x + 8, y - 96 + 4), fill=GOLD)
        d.rectangle((880, 960, 1040, 1030), outline=GOLD, width=3)
        d.text((893, 978), 'CORRELATOR', font=font(24), fill=GOLD)
        header(d, 'COMBINE THE SIGNALS, NOT THE DISHES', t)
        fx0, fy0, fw, fh = 1380, 700, 460, 220
        d.rectangle((fx0, fy0, fx0 + fw, fy0 + fh), outline=(60, 90, 120), width=2)
        d.text((fx0 + 10, fy0 - 34), 'VISIBILITY DATA', font=font(26), fill=PALE)
        pts = []
        for i in range(0, fw, 4):
            ph = i / fw * 14 - t * 5
            pts.append((fx0 + i, fy0 + fh / 2 + math.sin(ph) * fh * 0.32 * math.exp(-i / fw)))
        d.line(pts, fill=(140, 220, 255), width=3)
        label(d, (150, 150), 'PRECISE CLOCKS = PRECISE FRINGES', t, 3.0, 32, GOLD)
        footer(d)
        return img
    return frame


def reconstruction():
    bg = base(41)
    rng = random.Random(9)
    cx, cy, R = 960, 540, 210
    pts = []
    while len(pts) < 110:
        a = rng.random() * 6.28
        r = R + rng.gauss(0, 44)
        x = cx + math.cos(a) * r
        y = cy + math.sin(a) * r * 0.92
        if 300 < x < 1620 and 220 < y < 880:
            pts.append((x, y, rng.random()))

    def frame(t):
        img = bg.copy()
        ov = Image.new('RGBA', (W, H), (0, 0, 0, 0))
        p1 = ramp(t, 0.3, 4.0)
        p2 = ramp(t, 4.0, 4.0)
        shown = pts[:max(1, int(len(pts) * p1))]
        for x, y, j in shown:
            grow = 4 + 26 * p2
            a = int(235 * (1 - 0.55 * p2))
            glow(ov, x, y, grow, (255, int(150 + 60 * j), 50), alpha=a, steps=2)
        if p2 > 0.4:
            q = ramp(t, 7.6, 2.4)
            glow(ov, cx, cy, int(R * 1.3), (255, 140, 30), alpha=int(150 * q), steps=8)
            ring = ImageDraw.Draw(ov)
            for w in range(5):
                ring.ellipse((cx - R + w * 5, cy - R * 0.92 + w * 5, cx + R - w * 5,
                              cy + R * 0.92 - w * 5),
                             outline=(255, 200, 110, int(235 * q)), width=4)
        img = Image.alpha_composite(img.convert('RGBA'), ov).convert('RGB')
        d = ImageDraw.Draw(img)
        if p2 > 0.55:
            d.ellipse((cx - R * 0.42, cy - R * 0.40, cx + R * 0.42, cy + R * 0.40), fill=(5, 6, 10))
        header(d, 'FROM SPARSE DATA TO AN IMAGE', t)
        label(d, (150, 170), 'FEW MEASUREMENTS', t, 0.5, 32, PALE)
        label(d, (1180, 170), 'ALGORITHMS FILL THE GAPS', t, 4.2, 32, GOLD)
        label(d, (150, 920), 'RECONSTRUCTION  ≠  ORDINARY PHOTOGRAPH', t, 8.4, 34, WHITE)
        footer(d)
        return img
    return frame


def earth_globe():
    bg = base(53)
    cx, cy, R = 960, 580, 300
    dishes = [(20, 10), (44, 55), (-24, 100), (37, 150), (19, 200), (-33, 250),
              (48, 300), (60, 340), (-12, 30), (30, 130), (-40, 220), (12, 320)]
    ax, ay = cx, cy - R - 60

    def project(latd, lond, t):
        lat = math.radians(latd)
        lam = math.radians(lond) + t * 0.30
        x3 = math.cos(lat) * math.sin(lam)
        z3 = math.cos(lat) * math.cos(lam)
        y3 = math.sin(lat)
        return cx + x3 * R, cy - y3 * R * 0.98, z3

    def frame(t):
        img = bg.copy()
        ov = Image.new('RGBA', (W, H), (0, 0, 0, 0))
        d0 = ImageDraw.Draw(ov)
        glow(ov, cx, cy, R + 90, (40, 90, 160), alpha=60, steps=8)
        for k in range(12):
            lam = k * math.pi / 6 + t * 0.30
            xr = abs(math.cos(lam)) * R
            d0.ellipse((cx - xr, cy - R, cx + xr, cy + R), outline=(70, 120, 170, 140), width=2)
        for latd in (-60, -30, 0, 30, 60):
            lat = math.radians(latd)
            yy = cy - math.sin(lat) * R * 0.98
            xr = math.cos(lat) * R
            d0.ellipse((cx - xr, yy - 12, cx + xr, yy + 12), outline=(70, 120, 170, 140), width=2)
        for k, (latd, lond) in enumerate(dishes):
            x, y, z = project(latd, lond, t)
            if z > 0:
                pulse = 0.5 + 0.5 * math.sin(t * 5 + k)
                glow(ov, x, y, 14 + 8 * pulse, (80, 220, 255), alpha=230, steps=3)
                d0.line([(x, y), (ax, ay)], fill=(120, 210, 240, 120), width=2)
            else:
                d0.ellipse((x - 5, y - 5, x + 5, y + 5), fill=(80, 140, 180, 110))
        img = Image.alpha_composite(img.convert('RGBA'), ov).convert('RGB')
        d = ImageDraw.Draw(img)
        d.polygon([(ax, ay - 46), (ax - 16, ay - 8), (ax + 16, ay - 8)], fill=GOLD)
        d.text((ax + 26, ay - 40), 'M87  →  55 MILLION LY', font=font(28), fill=GOLD)
        header(d, 'EARTH-SIZED ... BUT VIRTUAL', t)
        label(d, (150, 170), '8 RADIO FACILITIES', t, 1.2, 34, PALE)
        label(d, (1370, 950), 'ONE TARGET, ONE CLOCK', t, 3.0, 30, BLUE)
        footer(d)
        return img
    return frame


def scale_comparison():
    bg = base(61)

    def frame(t):
        img = bg.copy()
        d = ImageDraw.Draw(img)
        p = ramp(t, 0.5, 7.0)
        glow_ov = Image.new('RGBA', (W, H), (0, 0, 0, 0))
        glow(glow_ov, 430, 560, 90, (255, 190, 70), alpha=200, steps=5)
        img = Image.alpha_composite(img.convert('RGBA'), glow_ov).convert('RGB')
        d = ImageDraw.Draw(img)
        d.ellipse((390, 520, 470, 600), fill=(255, 200, 90))
        d.text((330, 640), 'OUR SUN  =  1', font=font(34), fill=WHITE)
        cols, rows = 20, 9
        total = cols * rows
        count = int(total * p)
        for i in range(count):
            gx = 700 + (i % cols) * 52
            gy = 250 + (i // cols) * 62
            d.ellipse((gx, gy, gx + 16, gy + 16), fill=(255, 170 + (i % 5) * 12, 60))
        billions = 6.5 * p
        d.text((700, 840), 'MASS OF M87*  ≈  %.1f BILLION SUNS' % billions, font=font(44), fill=GOLD)
        header(d, 'A GIANT BY ANY MEASURE', t)
        label(d, (700, 180), 'EACH DOT = ONE SUN', t, 1.0, 28, PALE)
        footer(d)
        return img
    return frame


def distance_lighttravel():
    bg = base(71, stars=220)

    def frame(t):
        img = bg.copy()
        ov = Image.new('RGBA', (W, H), (0, 0, 0, 0))
        d0 = ImageDraw.Draw(ov)
        y = 560
        d0.line([(210, y), (1710, y)], fill=(90, 120, 150, 220), width=3)
        glow(ov, 210, y, 70, (255, 200, 120), alpha=120, steps=5)
        glow(ov, 1710, y, 52, (90, 170, 255), alpha=170, steps=5)
        p = ramp(t, 0.8, 8.5)
        x = 210 + p * 1500
        for k in range(12):
            glow(ov, x - k * 14, y, 12, (255, 240, 190), alpha=int(200 - k * 15), steps=2)
        img = Image.alpha_composite(img.convert('RGBA'), ov).convert('RGB')
        d = ImageDraw.Draw(img)
        d.arc((160, 510, 260, 610), 0, 360, fill=(255, 210, 130), width=4)
        d.arc((180, 530, 240, 590), 0, 360, fill=(255, 230, 170), width=3)
        d.ellipse((1666, 516, 1754, 604), fill=(70, 140, 220))
        d.text((1620, 630), 'EARTH', font=font(30), fill=PALE)
        years = int(55_000_000 * p)
        d.text((560, 250), f'{years:,}', font=font(72), fill=GOLD)
        d.text((600, 340), 'YEARS OF TRAVEL (ROUNDED)', font=font(30), fill=PALE)
        header(d, 'THE LIGHT LEFT LONG BEFORE WE LOOKED', t)
        label(d, (560, 430), 'LIGHT-YEAR = DISTANCE, NOT TIME', t, 2.0, 32, BLUE)
        footer(d)
        return img
    return frame


def jet():
    bg = base(83)
    cx, cy = 960, 560

    def frame(t):
        img = bg.copy()
        ov = Image.new('RGBA', (W, H), (0, 0, 0, 0))
        rng = random.Random(5)
        for i in range(130):
            side = 1 if i % 2 else -1
            life = (t * (0.5 + rng.random() * 0.6) + rng.random()) % 1.0
            dist = life * 430
            spread = 16 + dist * 0.16
            ang = life * 9 + i
            x = cx + math.sin(ang) * spread
            y = cy - side * (70 + dist)
            a = int(220 * (1 - life))
            glow(ov, x, y, 4 + 5 * (1 - life), (150, 210, 255), alpha=a, steps=2)
        for s in (-1, 1):
            for h in range(3):
                pts = []
                for k in range(30):
                    life = k / 29
                    pts.append((cx + math.sin(life * 7 + t * 2 + h * 2) * (18 + life * 70),
                                cy - s * (70 + life * 430)))
                ImageDraw.Draw(ov).line(pts, fill=(90, 150, 220, 90), width=2)
        glow(ov, cx, cy, 150, (255, 150, 50), alpha=120, steps=6)
        img = Image.alpha_composite(img.convert('RGBA'), ov).convert('RGB')
        d = ImageDraw.Draw(img)
        d.ellipse((cx - 66, cy - 66, cx + 66, cy + 66), fill=(6, 8, 14))
        d.ellipse((cx - 66, cy - 66, cx + 66, cy + 66), outline=(255, 180, 80), width=4)
        d.ellipse((cx - 190, cy - 42, cx + 190, cy + 42), outline=(200, 130, 60), width=3)
        header(d, 'JETS: THE UNSEEN FIREHOSE', t)
        label(d, (1250, 250), 'PARTICLES NEAR LIGHT-SPEED', t, 1.4, 32, GOLD)
        label(d, (150, 900), 'MAGNETIC FIELDS SHAPE THE FLOW', t, 3.2, 30, PALE)
        footer(d)
        return img
    return frame


ANIMS = {
    'accretion-disk': accretion_disk,
    'light-bending': light_bending,
    'interferometry': interferometry,
    'reconstruction': reconstruction,
    'earth-globe': earth_globe,
    'scale-comparison': scale_comparison,
    'distance-lighttravel': distance_lighttravel,
    'jet': jet,
}

if __name__ == '__main__':
    import sys
    OUT.mkdir(exist_ok=True)
    only = sys.argv[1:]
    for name, factory in ANIMS.items():
        if only and name not in only:
            continue
        frames = (factory()(i / FPS) for i in range(N))
        finish(frames, name + '.mp4')
