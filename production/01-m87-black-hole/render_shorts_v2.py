"""Vertical Shorts v2 (1080x1920): explainer-animation middle act per Short.

Segment 2 of each Short is replaced by a verticalized original explainer
(sharp centre panel over a blurred, darkened fill), with dip transitions and
whoosh SFX at both internal cuts. Captions and narration unchanged.
"""
from pathlib import Path
import json
import re
import subprocess

import imageio_ffmpeg
from PIL import Image, ImageOps

ROOT = Path(__file__).resolve().parent
FF = imageio_ffmpeg.get_ffmpeg_exe()
FONT = '/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf'
FONTS = ROOT / 'fonts'
W, H, FPS = 1080, 1920, 24
OUTDIR = ROOT / 'final'
STYLE = ("FontName=Noto Sans Devanagari,FontSize=56,PrimaryColour=&H00FFFFFF,"
         "OutlineColour=&H96000000,BorderStyle=1,Outline=3,Shadow=1.4,Alignment=2,MarginV=470")
SPECS = [
    (1, ['02-horizon.png', '02-horizon.png'], ['BLACK HOLE KA RAAZ', 'SHADOW != HORIZON', 'NOT AN INSIDE PHOTO'],
     'horizon-vs-shadow.mp4'),
    (2, ['03-observatories.png', '03-observatories.png'], ['DHARTI KA TELESCOPE?', '8 RADIO FACILITIES', 'ONE VIRTUAL NETWORK'],
     'earth-globe.mp4'),
    (3, ['01-galaxy.png', '01-galaxy.png'], ['KITNI PURANI IMAGE?', '~55 MILLION LIGHT-YEARS', '2017 DATA / 2019 IMAGE'],
     'distance-lighttravel.mp4'),
    (4, ['02-horizon.png', '02-horizon.png'], ['REAL PHOTO YA ART?', 'RADIO DATA + ANALYSIS', 'OBSERVATION != ART'],
     'reconstruction.mp4'),
]


def run(cmd, timeout=1200):
    return subprocess.run(cmd, check=True, capture_output=True, text=True, timeout=timeout)


def duration(path):
    r = subprocess.run([FF, '-hide_banner', '-i', str(path), '-f', 'null', '-'],
                       capture_output=True, text=True, timeout=120)
    m = re.search(r'Duration: (\d+):(\d+):(\d+(?:\.\d+)?)', r.stderr)
    if r.returncode or not m:
        raise RuntimeError('Cannot decode ' + path.name)
    h, mi, s = m.groups()
    return int(h) * 3600 + int(mi) * 60 + float(s)


def measure(path):
    r = run([FF, '-hide_banner', '-nostats', '-i', str(path), '-af',
             'loudnorm=I=-14:TP=-1.5:LRA=11:print_format=json', '-f', 'null', '-'])
    return json.loads(r.stderr[r.stderr.rfind('{'):r.stderr.rfind('}') + 1])


def loudnorm(m):
    return ('loudnorm=I=-14:TP=-1.5:LRA=11:measured_I={input_i}:measured_TP={input_tp}:'
            'measured_LRA={input_lra}:measured_thresh={input_thresh}:offset={target_offset}:'
            'linear=true').format(**m)


def srt_to_ass(srt_path, ass_path, play_w, play_h, fontsize, margin_v):
    def ts(seconds):
        cs = round(seconds * 100)
        h, cs = divmod(cs, 360000)
        m, cs = divmod(cs, 6000)
        s, cs = divmod(cs, 100)
        return f'{h}:{m:02}:{s:02}.{cs:02}'

    def parse(stamp):
        h, m, rest = stamp.split(':')
        s, ms = rest.split(',')
        return int(h) * 3600 + int(m) * 60 + int(s) + int(ms) / 1000

    blocks = re.split(r'\n\s*\n', Path(srt_path).read_text(encoding='utf-8').strip())
    lines = []
    for block in blocks:
        rows = block.strip().splitlines()
        if len(rows) < 3:
            continue
        start, end = [x.strip() for x in rows[1].split('-->')]
        text = r'\N'.join(r.strip() for r in rows[2:])
        lines.append(f'Dialogue: 0,{ts(parse(start))},{ts(parse(end))},Caption,,0,0,0,,{text}')
    header = (
        '[Script Info]\nScriptType: v4.00+\n'
        f'PlayResX: {play_w}\nPlayResY: {play_h}\n'
        'WrapStyle: 0\nScaledBorderAndShadow: yes\n\n'
        '[V4+ Styles]\n'
        'Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, '
        'Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, '
        'Shadow, Alignment, MarginL, MarginR, MarginV, Encoding\n'
        f'Style: Caption,Noto Sans Devanagari,{fontsize},&H00FFFFFF,&H00FFFFFF,&H96000000,&H96000000,'
        f'0,0,0,0,100,100,0,0,1,3,1.4,2,60,60,{margin_v},1\n\n'
        '[Events]\nFormat: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text\n')
    Path(ass_path).write_text(header + '\n'.join(lines) + '\n', encoding='utf-8')


def verticalize(clip):
    out = OUTDIR / f'_vert-{clip}'
    if out.exists():
        return out
    run([FF, '-v', 'error', '-y', '-i', str(ROOT / 'motion' / clip), '-filter_complex',
         '[0:v]scale=1080:-2,setsar=1[fg];'
         '[0:v]scale=1080:1920:force_original_aspect_ratio=increase,crop=1080:1920,'
         'boxblur=26:3,eq=brightness=-0.16:saturation=0.9[bg];'
         '[bg][fg]overlay=(W-w)/2:(H-h)/2-120,fps=24,format=yuv420p[v]',
         '-map', '[v]', '-an', '-c:v', 'libx264', '-preset', 'veryfast', '-crf', '21',
         '-t', '12', str(out)])
    return out


def render(number, images, texts, explainer):
    OUTDIR.mkdir(exist_ok=True)
    build = OUTDIR / '_short-frames'
    build.mkdir(exist_ok=True)
    audio = ROOT / 'voice' / f'short-{number:02}.mp3'
    srt = ROOT / 'captions' / f'short-{number:02}-ESTIMATED.srt'
    dur = duration(audio)
    if not 30 <= dur <= 60:
        raise ValueError('Short audio duration outside 30-60 seconds')
    seg = dur / 3
    vert = verticalize(explainer)

    cmd = [FF, '-v', 'error', '-y']
    for n, name in enumerate(images):
        frame = build / f'short-{number}-{n}.jpg'
        img = ImageOps.fit(Image.open(ROOT / 'visuals' / name).convert('RGB'),
                           (W + 240, H + 240), method=Image.Resampling.LANCZOS)
        img.save(frame, quality=92)
        cmd += ['-loop', '1', '-framerate', str(FPS), '-t', f'{seg + .15:.3f}', '-i', str(frame)]
    cmd += ['-i', str(vert)]
    filters = []
    # scene 0 and 2: camera-motion stills; scene 1: verticalized explainer (acts as middle beat)
    for n, idx in ((0, 0), (2, 1)):
        filters.append(
            f"[{idx}:v]crop={W}:{H}:x='120+80*sin(t/4+{n})':y='120+55*cos(t/5+{n})',"
            f"setsar=1,fps={FPS},trim=duration={seg:.3f},setpts=PTS-STARTPTS,"
            f"drawbox=x=0:y=0:w=iw:h=210:color=0x101B31@0.85:t=fill,"
            f"drawbox=x=0:y=1520:w=iw:h=400:color=0x101B31@0.92:t=fill,"
            f"drawbox=x=50:y=1540:w=10:h=260:color=0x26A7D9:t=fill,"
            f"drawtext=fontfile={FONT}:text='{texts[n]}':fontcolor=white:fontsize=50:x=(w-text_w)/2:y=88,"
            f"drawtext=fontfile={FONT}:text='RAAZVERSE':fontcolor=0xF2B84B:fontsize=46:x=84:y=1590,"
            f"drawtext=fontfile={FONT}:text='SCIENCE MYSTERY':fontcolor=white:fontsize=38:x=84:y=1674,"
            f"drawtext=fontfile={FONT}:text='AI ILLUSTRATION  /  CONCEPT ART':fontcolor=0xB5DAE9:"
            f"fontsize=30:x=84:y=1776,"
            f"fade=t=in:st=0:d=0.3,fade=t=out:st={seg - 0.3:.3f}:d=0.3[v{n}]")
    filters.append(
        f"[2:v]trim=duration={seg:.3f},setpts=PTS-STARTPTS,"
        f"drawbox=x=0:y=0:w=iw:h=210:color=0x101B31@0.85:t=fill,"
        f"drawbox=x=0:y=1520:w=iw:h=400:color=0x101B31@0.92:t=fill,"
        f"drawbox=x=50:y=1540:w=10:h=260:color=0x26A7D9:t=fill,"
        f"drawtext=fontfile={FONT}:text='{texts[1]}':fontcolor=white:fontsize=50:x=(w-text_w)/2:y=88,"
        f"drawtext=fontfile={FONT}:text='RAAZVERSE':fontcolor=0xF2B84B:fontsize=46:x=84:y=1590,"
        f"drawtext=fontfile={FONT}:text='SCIENCE MYSTERY':fontcolor=white:fontsize=38:x=84:y=1674,"
        f"drawtext=fontfile={FONT}:text='ORIGINAL ANIMATION  /  CONCEPT ART':fontcolor=0xB5DAE9:"
        f"fontsize=30:x=84:y=1776,"
        f"fade=t=in:st=0:d=0.3,fade=t=out:st={seg - 0.3:.3f}:d=0.3[v1]")
    filters.append('[v0][v1][v2]concat=n=3:v=1:a=0[vc]')
    picture = OUTDIR / f'_short-{number:02}-picture.mp4'
    cmd += ['-filter_complex', ';'.join(filters), '-map', '[vc]', '-an',
            '-c:v', 'libx264', '-preset', 'veryfast', '-crf', '21', '-pix_fmt', 'yuv420p',
            '-threads', '2', str(picture)]
    run(cmd)
    print(f'short {number}: picture done', flush=True)

    mix = OUTDIR / f'_short-{number:02}-mix.wav'
    run([FF, '-v', 'error', '-y', '-i', str(audio), '-stream_loop', '-1',
         '-i', str(ROOT / 'audio' / 'mystery-bed.mp3'),
         '-i', str(ROOT / 'audio' / 'whoosh.mp3'), '-i', str(ROOT / 'audio' / 'whoosh.mp3'),
         '-filter_complex',
         '[0:a]aresample=48000,pan=stereo|c0=c0|c1=c0[voice];'
         '[1:a]aresample=48000,volume=0.30[bed];'
         '[bed][voice]sidechaincompress=threshold=0.028:ratio=9:attack=12:release=380[duck];'
         f'[2:a]aresample=48000,adelay={int(seg * 1000)}|{int(seg * 1000)},volume=0.5[w1];'
         f'[3:a]aresample=48000,adelay={int(2 * seg * 1000)}|{int(2 * seg * 1000)},volume=0.5[w2];'
         '[voice][duck][w1][w2]amix=inputs=4:duration=first:dropout_transition=0:normalize=0,'
         f'atrim=0:{dur:.3f}[mix]',
         '-map', '[mix]', '-c:a', 'pcm_s16le', str(mix)])
    m = measure(mix)

    ass = OUTDIR / f'_short-{number:02}.ass'
    srt_to_ass(srt, ass, W, H, 78, 470)
    target = OUTDIR / f'short-{number:02}-FINAL-v2-1080x1920.mp4'
    run([FF, '-v', 'error', '-y', '-i', str(picture), '-i', str(mix),
         '-vf', f"ass={ass}:fontsdir={FONTS},fade=t=out:st={dur - .5:.3f}:d=0.5",
         '-af', loudnorm(m) + f',afade=t=out:st={dur - .5:.3f}:d=0.5',
         '-t', f'{dur:.3f}', '-c:v', 'libx264', '-preset', 'veryfast', '-crf', '21',
         '-pix_fmt', 'yuv420p', '-c:a', 'aac', '-b:a', '160k', '-ar', '48000',
         '-movflags', '+faststart', str(target)])
    check = subprocess.run([FF, '-v', 'error', '-xerror', '-i', str(target), '-f', 'null', '-'],
                           capture_output=True, timeout=300)
    if check.returncode:
        raise RuntimeError('Full decode failed for ' + target.name)
    print(f'{target.name}: {dur:.2f}s full decode OK', flush=True)


if __name__ == '__main__':
    for spec in SPECS:
        render(*spec)
