"""Final long-form render for the M87 episode.

Video: the motion-review cut (panning AI illustrations, three original animated
explainers, credited EHT observation) with script-aligned Devanagari captions and
corrected on-screen labels. Audio: narration plus an original synthesized ambient
bed, sidechain-ducked and loudness-normalised to -14 LUFS / -1.5 dBTP (two-pass).

Captions are script-derived estimates aligned per narration clip (see
captions/README.md); they are not a forced-alignment transcript.
"""
from pathlib import Path
import json
import re
import subprocess

import imageio_ffmpeg

ROOT = Path(__file__).resolve().parent
FF = imageio_ffmpeg.get_ffmpeg_exe()
SRC = ROOT / 'motion-review-REVIEW-ONLY.mp4'
OUTDIR = ROOT / 'final'
OUT = OUTDIR / 'm87-black-hole-FINAL-1080p.mp4'
VOICE = ROOT / 'voice' / 'narration-draft.mp3'
BED = ROOT / 'audio' / 'mystery-bed.mp3'
SRT = ROOT / 'captions' / 'long-ESTIMATED.srt'
FONTS = ROOT / 'fonts'
FONT = '/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf'
STYLE = ("FontName=Noto Sans Devanagari,FontSize=42,PrimaryColour=&H00FFFFFF,"
         "OutlineColour=&H96000000,BorderStyle=1,Outline=2.4,Shadow=1.2,Alignment=2,MarginV=86")
# Segments that carry their own full-frame design (explainers / credited observation).
ENA = "not(between(t,45,57)+between(t,162,174)+between(t,208,220)+between(t,340,352))"


def run(cmd, timeout=1800):
    return subprocess.run(cmd, check=True, capture_output=True, text=True, timeout=timeout)


def measure(path):
    r = run([FF, '-hide_banner', '-nostats', '-i', str(path), '-af',
             'loudnorm=I=-14:TP=-1.5:LRA=11:print_format=json', '-f', 'null', '-'])
    return json.loads(r.stderr[r.stderr.rfind('{'):r.stderr.rfind('}') + 1])


def loudnorm_filter(m):
    return ('loudnorm=I=-14:TP=-1.5:LRA=11:measured_I={input_i}:measured_TP={input_tp}:'
            'measured_LRA={input_lra}:measured_thresh={input_thresh}:offset={target_offset}:'
            'linear=true').format(**m)


def main():
    OUTDIR.mkdir(exist_ok=True)
    mix = OUTDIR / '_mix-raw.wav'
    run([FF, '-v', 'error', '-y', '-i', str(VOICE), '-stream_loop', '-1', '-i', str(BED),
         '-filter_complex',
         '[0:a]aresample=48000,pan=stereo|c0=c0|c1=c0[voice];'
         '[1:a]aresample=48000,volume=0.32[bed];'
         '[bed][voice]sidechaincompress=threshold=0.028:ratio=9:attack=12:release=380[duck];'
         '[voice][duck]amix=inputs=2:duration=first:dropout_transition=0:normalize=0[mix]',
         '-map', '[mix]', '-c:a', 'pcm_s16le', str(mix)])
    print('mix built', flush=True)
    m = measure(mix)
    print('mix measured I', m['input_i'], 'TP', m['input_tp'], 'LRA', m['input_lra'], flush=True)

    vf = (f"drawbox=x=900:y=0:w=iw-900:h=108:color=0x101B31:t=fill:enable='{ENA}',"
          f"drawtext=fontfile={FONT}:text='AI ILLUSTRATION  /  CONCEPT ART':fontsize=22:"
          f"fontcolor=0xABD9EA:x=w-tw-65:y=42:enable='{ENA}',"
          f"subtitles={SRT}:fontsdir={FONTS}:force_style='{STYLE}'")
    run([FF, '-v', 'error', '-y', '-i', str(SRC), '-i', str(mix),
         '-vf', vf, '-af', loudnorm_filter(m),
         '-c:v', 'libx264', '-preset', 'veryfast', '-crf', '23', '-pix_fmt', 'yuv420p',
         '-r', '24', '-c:a', 'aac', '-b:a', '192k', '-ar', '48000',
         '-movflags', '+faststart', str(OUT)])
    check = subprocess.run([FF, '-v', 'error', '-xerror', '-i', str(OUT), '-f', 'null', '-'],
                           capture_output=True, timeout=900)
    if check.returncode:
        raise RuntimeError('Final long render failed full decode')
    r = run([FF, '-hide_banner', '-nostats', '-i', str(OUT), '-af', 'ebur128=peak=true',
             '-f', 'null', '-'])
    tail = r.stderr[r.stderr.rfind('Summary:'):]
    print(tail.strip()[:400], flush=True)
    print(OUT, 'bytes:', OUT.stat().st_size, 'full decode OK', flush=True)


if __name__ == '__main__':
    main()
