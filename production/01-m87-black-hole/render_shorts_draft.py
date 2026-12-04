"""Render reproducible motion-graphic rough cuts; never upload them as final.

Requires Pillow and imageio-ffmpeg. Drawn headlines are NOT transcript captions.
All timing is approximate; narration, terms, subtitles and rights need review.
"""
import re
import subprocess
from pathlib import Path

import imageio_ffmpeg
from PIL import Image, ImageOps

ROOT = Path(__file__).resolve().parent
FFMPEG = imageio_ffmpeg.get_ffmpeg_exe()
FONT = '/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf'
W, H, FPS = 540, 960, 24  # draft resolution, not delivery resolution
SPECS = [
    (1, ['02-horizon.png', '01-galaxy.png', '02-horizon.png'], ['BLACK HOLE KA RAAZ', 'SHADOW != HORIZON', 'NOT AN INSIDE PHOTO']),
    (2, ['03-observatories.png', '04-earth-network.png', '03-observatories.png'], ['DHARTI KA TELESCOPE?', '8 RADIO FACILITIES', 'ONE VIRTUAL NETWORK']),
    (3, ['01-galaxy.png', '04-earth-network.png', '01-galaxy.png'], ['KITNI PURANI IMAGE?', '~55 MILLION LIGHT-YEARS', '2017 DATA / 2019 IMAGE']),
    (4, ['02-horizon.png', '03-observatories.png', '02-horizon.png'], ['REAL PHOTO YA ART?', 'RADIO DATA + ANALYSIS', 'OBSERVATION != ART']),
]


def audio_duration(path):
    result = subprocess.run([FFMPEG, '-hide_banner', '-i', str(path), '-f', 'null', '-'],
                            capture_output=True, text=True, timeout=120)
    match = re.search(r'Duration: (\d+):(\d+):(\d+(?:\.\d+)?)', result.stderr)
    if result.returncode != 0 or match is None:
        raise RuntimeError(f'Could not decode input audio: {path.name}')
    h, m, s = match.groups()
    return int(h)*3600 + int(m)*60 + float(s)


def render(number, images, texts):
    out = ROOT / 'draft-shorts'; build = out / '_frames'
    out.mkdir(parents=True, exist_ok=True); build.mkdir(exist_ok=True)
    audio = ROOT / 'voice' / f'short-{number:02}.mp3'
    duration = audio_duration(audio)
    if not 30 <= duration <= 60: raise ValueError('Short audio duration outside 30–60 seconds')
    seg = duration / 3
    cmd = [FFMPEG, '-v', 'error', '-y']
    for n, name in enumerate(images):
        source = ROOT / 'visuals' / name
        frame = build / f'short-{number}-{n}.jpg'
        img = ImageOps.fit(Image.open(source).convert('RGB'), (W+120, H+120), method=Image.Resampling.LANCZOS)
        img.save(frame, quality=92)
        cmd += ['-loop', '1', '-framerate', str(FPS), '-t', f'{seg + .15:.3f}', '-i', str(frame)]
    cmd += ['-i', str(audio), '-stream_loop', '-1', '-i', str(ROOT / 'audio' / 'mystery-bed.mp3')]
    filters = []
    for n in range(3):
        # Explicit time-based camera motion, distinct cut points, title card and progress graphic.
        filters.append(f"[{n}:v]crop={W}:{H}:x='60+35*sin(t/4+{n})':y='60+25*cos(t/5+{n})',"
            f"setsar=1,fps={FPS},trim=duration={seg:.3f},setpts=PTS-STARTPTS,"
            f"drawbox=x=0:y=0:w=iw:h=105:color=0x101B31@0.82:t=fill,"
            f"drawbox=x=0:y=760:w=iw:h=200:color=0x101B31@0.88:t=fill,"
            f"drawbox=x=25:y=770:w=5:h=130:color=0x26A7D9:t=fill,"
            f"drawtext=fontfile={FONT}:text='{texts[n]}':fontcolor=white:fontsize=25:x=(w-text_w)/2:y=44,"
            f"drawtext=fontfile={FONT}:text='RAAZVERSE':fontcolor=0xF2B84B:fontsize=23:x=42:y=795,"
            f"drawtext=fontfile={FONT}:text='SCIENCE MYSTERY':fontcolor=white:fontsize=19:x=42:y=837,"
            f"drawtext=fontfile={FONT}:text='AI ILLUSTRATION / ROUGH CUT':fontcolor=0xB5DAE9:fontsize=15:x=42:y=888[v{n}]")
    filters += ['[v0][v1][v2]concat=n=3:v=1:a=0[v]',
                '[3:a]volume=1.0[voice]', '[4:a]volume=0.10[music]',
                '[voice][music]amix=inputs=2:duration=first:dropout_transition=2,alimiter=limit=0.95[a]']
    target = out / f'short-{number:02}-ROUGH-CUT.mp4'
    cmd += ['-filter_complex', ';'.join(filters), '-map', '[v]', '-map', '[a]', '-t', f'{duration:.3f}',
            '-c:v', 'libx264', '-preset', 'ultrafast', '-crf', '23', '-pix_fmt', 'yuv420p',
            '-c:a', 'aac', '-b:a', '128k', '-movflags', '+faststart', str(target)]
    subprocess.run(cmd, check=True, timeout=600)
    result = subprocess.run([FFMPEG, '-v', 'error', '-xerror', '-i', str(target), '-f', 'null', '-'], capture_output=True, timeout=180)
    if result.returncode: raise RuntimeError('Full decode failed for ' + target.name)
    print(f'{target}: {duration:.2f}s; full decode OK; rough cut, not publication approved', flush=True)


if __name__ == '__main__':
    for spec in SPECS: render(*spec)
