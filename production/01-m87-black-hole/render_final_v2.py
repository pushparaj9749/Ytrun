"""Cinematic recompose of the M87 episode (v2).

Stage A: every scene is rebuilt from its still with strong Ken Burns motion,
vignette, film grain, colour grade, an animated lower-third title, and any
original explainer animations overlaid at the matching narration moments.
The credited EHT observation segment is built in-scene. 0.35 s dips between
scenes keep the narration/caption timeline untouched.
Stage B: exact concat -> base_v2.mp4.
Stage C: script-aligned Devanagari captions, a global progress bar, and a new
audio mix: narration + ducked ambient bed + SFX (whoosh per scene cut, riser
into the EHT reveal, soft impacts), loudness-normalised to -14 LUFS.
"""
from pathlib import Path
import json
import math
import random
import struct
import subprocess
import wave

import imageio_ffmpeg
from PIL import Image, ImageOps

ROOT = Path(__file__).resolve().parent
FF = imageio_ffmpeg.get_ffmpeg_exe()
FONT = '/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf'
FONTS = ROOT / 'fonts'
TMP = ROOT / 'final' / '_v2'
OUT = ROOT / 'final' / 'm87-black-hole-FINAL-v2-1080p.mp4'
SRT = ROOT / 'captions' / 'long-ESTIMATED.srt'
VOICE = ROOT / 'voice' / 'narration-draft.mp3'
BED = ROOT / 'audio' / 'mystery-bed.mp3'
STYLE = ("FontName=Noto Sans Devanagari,FontSize=42,PrimaryColour=&H00FFFFFF,"
         "OutlineColour=&H96000000,BorderStyle=1,Outline=2.4,Shadow=1.2,Alignment=2,MarginV=86")
TOTAL = 558.36

# (index, name, still, title, duration, inserts[(clip-or-'OBS', absolute start)])
SCENES = [
    (0, '01-hook', '02-horizon.png', 'THE SHADOW OF M87', 26.60, [('accretion-disk.mp4', 8.0)]),
    (1, '02-horizon', '02-horizon.png', 'THE EVENT HORIZON', 59.88,
     [('horizon-vs-shadow.mp4', 40.0), ('light-bending.mp4', 64.0)]),
    (2, '03-m87', '01-galaxy.png', 'M87  /  A DISTANT GALAXY', 56.36,
     [('scale-comparison.mp4', 104.0)]),
    (3, '03b-distance', '01-galaxy.png', 'DISTANCE AND RESOLUTION', 53.44,
     [('cosmic-timeline.mp4', 150.0), ('distance-lighttravel.mp4', 172.0)]),
    (4, '04-telescopes', '04-earth-network.png', 'AN EARTH-SIZED NETWORK', 78.28,
     [('earth-globe.mp4', 208.0), ('virtual-network.mp4', 236.0), ('interferometry.mp4', 256.0)]),
    (5, '04b-data', '03-observatories.png', 'FROM SIGNALS TO IMAGE', 62.24,
     [('reconstruction.mp4', 286.0)]),
    (6, '05-shadow', '02-horizon.png', 'SHADOW IS NOT HORIZON', 71.72, [('OBS', 340.0)]),
    (7, '06-discovery', '03-observatories.png', 'EVIDENCE AND OPEN QUESTIONS', 59.36,
     [('jet.mp4', 424.0)]),
    (8, '06b-uncertainty', '04-earth-network.png', 'OBSERVATION OR ILLUSTRATION?', 53.16, []),
    (9, '07-payoff', '02-horizon.png', 'THE ANSWER AND THE NEXT QUESTION', 37.32,
     [('accretion-disk.mp4', 532.0)]),
]
SCENE_STARTS = []
_acc = 0.0
for s in SCENES:
    SCENE_STARTS.append(_acc)
    _acc += s[4]


def run(cmd, timeout=1800):
    return subprocess.run(cmd, check=True, capture_output=True, text=True, timeout=timeout)


def precompute_stills():
    TMP.mkdir(parents=True, exist_ok=True)
    for n, name, still, *_ in SCENES:
        src = Image.open(ROOT / 'visuals' / still).convert('RGB')
        ImageOps.fit(src, (2112, 1188), method=Image.Resampling.LANCZOS).save(
            TMP / f'sharp-{n}.jpg', quality=90)
        blurred = ImageOps.fit(src, (2304, 1296), method=Image.Resampling.LANCZOS)
        blurred = blurred.filter(__import__('PIL.ImageFilter', fromlist=['GaussianBlur']).GaussianBlur(16))
        blurred.save(TMP / f'blur-{n}.jpg', quality=82)


def render_scene(n, name, still, title, dur, inserts):
    sharp = TMP / f'sharp-{n}.jpg'
    blur = TMP / f'blur-{n}.jpg'
    cmd = [FF, '-v', 'error', '-y',
           '-loop', '1', '-framerate', '24', '-t', f'{dur:.3f}', '-i', str(blur),
           '-loop', '1', '-framerate', '24', '-t', f'{dur:.3f}', '-i', str(sharp)]
    input_index = {}
    next_input = 2
    for clip, _ in inserts:
        if clip == 'OBS':
            cmd += ['-loop', '1', '-framerate', '24', '-t', '12', '-i',
                    str(ROOT / 'visuals' / 'eht-m87-eso1907a-reference.jpg')]
        else:
            cmd += ['-i', str(ROOT / 'motion' / clip)]
        input_index[clip] = next_input
        next_input += 1
    f = []
    # background plate: heavily blurred, wider travel range (parallax feel)
    f.append(f"[0:v]crop=1920:1080:x='192+42*sin(t/15+{n})':y='108+34*cos(t/13+{n})',"
             f"eq=brightness=-0.10:saturation=0.85,setsar=1[bg]")
    # foreground: Ken Burns with larger zoom range and directional drift per scene
    f.append(f"[1:v]crop=1920:1080:x='56+52*sin(t/9+{n * 1.7})':y='54+44*cos(t/7.5+{n * 1.3})',"
             f"eq=contrast=1.05:saturation=1.08,setsar=1[fg]")
    f.append('[fg][bg]blend=all_mode=normal:all_opacity=0.94[v0]')
    current = '[v0]'
    for k, (clip, abs_start) in enumerate(inserts):
        rel = abs_start - SCENE_STARTS[n]
        idx = input_index[clip]
        if clip == 'OBS':
            f.append(f"[{idx}:v]scale=1920:1080:force_original_aspect_ratio=decrease,"
                     f"pad=1920:1080:(ow-iw)/2:(oh-ih)/2:color=0x101b31,setsar=1,"
                     f"drawbox=x=0:y=0:w=iw:h=96:color=0x101b31@0.94:t=fill,"
                     f"drawtext=fontfile={FONT}:text='EHT RADIO OBSERVATION - M87*':fontcolor=white:"
                     f"fontsize=34:x=55:y=30,"
                     f"drawbox=x=0:y=988:w=iw:h=92:color=0x101b31@0.94:t=fill,"
                     f"drawtext=fontfile={FONT}:text='Credit - EHT Collaboration  -  CC BY 4.0':"
                     f"fontcolor=white:fontsize=27:x=55:y=1015,"
                     f"setpts=PTS-STARTPTS+{rel:.3f}/TB[ins{k}]")
        else:
            f.append(f"[{idx}:v]setpts=PTS-STARTPTS+{rel:.3f}/TB[ins{k}]")
        f.append(f"{current}[ins{k}]overlay=eof_action=pass:repeatlast=0:"
                 f"enable='between(t,{rel:.3f},{rel + 12:.3f})'[b{k}]")
        current = f'[b{k}]'
    # brand bars + animated lower third, hidden while a full-frame insert plays
    if inserts:
        terms = '+'.join(f'between(t,{a - SCENE_STARTS[n]:.3f},{a - SCENE_STARTS[n] + 12:.3f})'
                         for _, a in inserts)
        ena = f"not({terms})"
    else:
        ena = '1'
    f.append(f"{current}drawbox=x=0:y=0:w=iw:h=104:color=0x101B31@0.72:t=fill:enable='{ena}',"
             f"drawbox=x=0:y=912:w=iw:h=168:color=0x101B31@0.78:t=fill:enable='{ena}',"
             f"drawtext=fontfile={FONT}:text='RAAZVERSE':fontsize=38:fontcolor=0xF2B84B:x=68:y=32:"
             f"enable='{ena}',"
             f"drawtext=fontfile={FONT}:text='AI ILLUSTRATION  /  CONCEPT ART':fontsize=22:"
             f"fontcolor=0xABD9EA:x=w-tw-65:y=42:enable='{ena}',"
             f"drawbox=x=68:y=938:w='300*min(1,max(0,(t-0.2)/0.7))':h=6:color=0xF2B84B:t=fill:"
             f"enable='{ena}',"
             f"drawtext=fontfile={FONT}:text='{title}':fontsize=44:fontcolor=white:x=68:y=958:"
             f"alpha='min(1,max(0,(t-0.25)/0.8))':enable='{ena}',"
             f"vignette=PI/5,noise=alls=5:allf=t+u,"
             f"fade=t=in:st=0:d=0.35,fade=t=out:st={dur - 0.35:.3f}:d=0.35,format=yuv420p[v]")
    cmd += ['-filter_complex', ';'.join(f), '-map', '[v]', '-an',
            '-c:v', 'libx264', '-preset', 'veryfast', '-crf', '21', '-r', '24',
            '-threads', '2', str(TMP / f'part-{n:02}.mp4')]
    run(cmd)
    print('scene', n, name, 'rendered', flush=True)


def make_riser():
    out = ROOT / 'audio' / 'riser.wav'
    if out.exists():
        return out
    sr, dur = 48000, 3.2
    n = int(sr * dur)
    rng = random.Random(2)
    with wave.open(str(out), 'w') as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(sr)
        phase = 0.0
        frames = bytearray()
        for i in range(n):
            p = i / n
            f0 = 170 + (980 - 170) * p ** 1.5
            phase += 2 * math.pi * f0 / sr
            env = p ** 2.2
            s = 0.45 * math.sin(phase) * env
            if p > 0.55:
                s += 0.22 * (rng.random() * 2 - 1) * ((p - 0.55) / 0.45) ** 2
            frames += struct.pack('<h', int(max(-1, min(1, s)) * 32000))
        w.writeframes(bytes(frames))
    return out


def build_audio():
    riser = make_riser()
    sfx = TMP / 'sfx.wav'
    cmd = [FF, '-v', 'error', '-y']
    delays = []
    inputs = 0
    for start in SCENE_STARTS[1:]:
        cmd += ['-i', str(ROOT / 'audio' / 'whoosh.mp3')]
        delays.append((inputs, int(start * 1000), 0.5))
        inputs += 1
    for path, ms, vol in [(riser, 336_600, 0.55), (ROOT / 'audio' / 'soft-impact.mp3', 340_200, 0.7),
                          (ROOT / 'audio' / 'soft-impact.mp3', 521_200, 0.6)]:
        cmd += ['-i', str(path)]
        delays.append((inputs, ms, vol))
        inputs += 1
    fl = []
    for i, ms, vol in delays:
        fl.append(f'[{i}:a]aresample=48000,adelay={ms}|{ms},volume={vol}[s{i}]')
    fl.append(''.join(f'[s{i}]' for i in range(inputs)) +
              f'amix=inputs={inputs}:normalize=0:duration=longest,apad=whole_dur={TOTAL}[sfx]')
    cmd += ['-filter_complex', ';'.join(fl), '-map', '[sfx]', '-t', f'{TOTAL}',
            '-c:a', 'pcm_s16le', str(sfx)]
    run(cmd)
    mix = TMP / 'mix-raw.wav'
    run([FF, '-v', 'error', '-y', '-i', str(VOICE), '-stream_loop', '-1', '-i', str(BED),
         '-i', str(sfx),
         '-filter_complex',
         '[0:a]aresample=48000,pan=stereo|c0=c0|c1=c0[voice];'
         '[1:a]aresample=48000,volume=0.30[bed];'
         '[bed][voice]sidechaincompress=threshold=0.028:ratio=9:attack=12:release=380[duck];'
         '[2:a]aresample=48000,pan=stereo|c0=c0|c1=c0[sfxs];'
         '[voice][duck][sfxs]amix=inputs=3:duration=first:dropout_transition=0:normalize=0[mix]',
         '-map', '[mix]', '-c:a', 'pcm_s16le', str(mix)])
    r = run([FF, '-hide_banner', '-nostats', '-i', str(mix), '-af',
             'loudnorm=I=-14:TP=-1.5:LRA=11:print_format=json', '-f', 'null', '-'])
    return mix, json.loads(r.stderr[r.stderr.rfind('{'):r.stderr.rfind('}') + 1])


def main():
    precompute_stills()
    for scene in SCENES:
        render_scene(*scene)
    lst = TMP / 'concat.txt'
    lst.write_text(''.join(f"file 'part-{s[0]:02}.mp4'\nduration {s[4]:.3f}\n" for s in SCENES))
    base = TMP / 'base_v2.mp4'
    run([FF, '-v', 'error', '-y', '-f', 'concat', '-safe', '0', '-i', str(lst),
         '-c', 'copy', '-movflags', '+faststart', str(base)])
    print('base concatenated', flush=True)
    mix, m = build_audio()
    ln = ('loudnorm=I=-14:TP=-1.5:LRA=11:measured_I={input_i}:measured_TP={input_tp}:'
          'measured_LRA={input_lra}:measured_thresh={input_thresh}:offset={target_offset}:'
          'linear=true').format(**m)
    vf = (f"drawbox=x=0:y=1072:w='iw*min(1,t/{TOTAL})':h=8:color=0xF2B84B@0.85:t=fill,"
          f"subtitles={SRT}:fontsdir={FONTS}:force_style='{STYLE}'")
    run([FF, '-v', 'error', '-y', '-i', str(base), '-i', str(mix),
         '-vf', vf, '-af', ln, '-c:v', 'libx264', '-preset', 'veryfast', '-crf', '23',
         '-pix_fmt', 'yuv420p', '-r', '24', '-c:a', 'aac', '-b:a', '192k', '-ar', '48000',
         '-movflags', '+faststart', str(OUT)])
    chk = subprocess.run([FF, '-v', 'error', '-xerror', '-i', str(OUT), '-f', 'null', '-'],
                         capture_output=True, timeout=900)
    if chk.returncode:
        raise RuntimeError('v2 failed full decode')
    r = run([FF, '-hide_banner', '-nostats', '-i', str(OUT), '-af', 'ebur128=peak=true',
             '-f', 'null', '-'])
    print(r.stderr[r.stderr.rfind('Summary:'):][:300], flush=True)
    print(OUT, OUT.stat().st_size, 'bytes; full decode OK', flush=True)


if __name__ == '__main__':
    main()
