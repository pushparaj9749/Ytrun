"""Render the four vertical Shorts for episode 02.

Each Short is cut from a complete long-form narration segment rather than a separate
recording: the session's speech-synthesis budget was exhausted, so the segments are
reused with a small pitch-preserving tempo change where a segment runs past 60 s.
Every Short still gets its own vertical shot list, its own explainer insert, its own
caption file and its own mix — these are independently edited, not crops of the long video.

Visuals come from the same licensed NASA B-roll manifest as the long video, using the
1080x1920 normalised variants. Landscape explainers are verticalised: sharp centre panel
over a blurred, scaled copy of the same frame.
"""
from __future__ import annotations

import json
import os
import re
import subprocess
import sys
from pathlib import Path

import imageio_ffmpeg

sys.path.insert(0, str(Path(__file__).resolve().parent))
import render_long as RL  # noqa: E402  (shared resolve/probe helpers)

FF = imageio_ffmpeg.get_ffmpeg_exe()
ROOT = Path(__file__).resolve().parent
TMP = ROOT / 'final' / '_shorts'
OUTDIR = ROOT / 'final'
QC = ROOT / 'final' / 'qc'
VOICE = ROOT / 'voice'
MOTION = ROOT / 'motion'
FONTS = ROOT.parent / '01-m87-black-hole' / 'fonts'
EP1_AUDIO = ROOT.parent / '01-m87-black-hole' / 'audio'
FONT = RL.FONT
W, H, FPS = 1080, 1920, 24
XFADE = 0.5

SPECS = [
    {
        'key': 'short-01', 'voice': '06-cheyava.mp3', 'scene': 5, 'atempo': 1.05,
        'title': 'CHEETAH KE DHABBE',
        'shots': [{'slot': 'cheeyava-falls', 'w': 1.2, 'push': True},
                  {'slot': 'mars-closeup-rock', 'w': 1.0},
                  {'slot': 'cheeyava-map', 'w': 1.1},
                  {'slot': 'rover-selfie', 'w': 0.9}],
        'inserts': [{'clip': 'leopard-spots.mp4', 'at_frac': 0.40, 'dur': 10.0}],
    },
    {
        'key': 'short-02', 'voice': '03-mars-before.mp3', 'scene': 2, 'atempo': 1.00,
        'title': 'MARS PAR NADIYAN',
        'shots': [{'slot': 'mars-delta', 'w': 1.1, 'push': True},
                  {'slot': 'mars-ancient-water', 'w': 1.0},
                  {'slot': 'maven-solar-wind', 'w': 1.1},
                  {'slot': 'mars-valleys', 'w': 0.9}],
        'inserts': [{'clip': 'magnetic-field.mp4', 'at_frac': 0.50, 'dur': 12.0}],
    },
    {
        'key': 'short-03', 'voice': '09-msr.mp3', 'scene': 8, 'atempo': 1.09,
        'title': 'SAMPLE WAPAS NAHI AAYEGA',
        'shots': [{'slot': 'msr-concept', 'w': 1.2, 'push': True},
                  {'slot': 'sample-depot', 'w': 1.0},
                  {'slot': 'sample-tubes', 'w': 1.1},
                  {'slot': 'mars-surface-still', 'w': 1.0}],
        'inserts': [],
    },
    {
        'key': 'short-04', 'voice': '08-delta2026.mp3', 'scene': 7, 'atempo': 1.00,
        'title': 'ZAMEEN KE NEECHE DELTA',
        'shots': [{'slot': 'rimfax', 'w': 1.1, 'push': True},
                  {'slot': 'mars-traverse', 'w': 1.0},
                  {'slot': 'rover-drive', 'w': 1.1}],
        'inserts': [{'clip': 'radar-section.mp4', 'at_frac': 0.30, 'dur': 12.0}],
    },
]


def build_voice(spec: dict) -> Path:
    TMP.mkdir(parents=True, exist_ok=True)
    out = TMP / f"{spec['key']}-voice.wav"
    af = f"atempo={spec['atempo']:.3f}" if spec['atempo'] != 1.0 else 'anull'
    RL.run([FF, '-v', 'error', '-y', '-i', str(VOICE / spec['voice']), '-af', af,
            '-ar', '48000', '-ac', '2', '-c:a', 'pcm_s16le', str(out)])
    return out


def build_shot(tag: str, shot: dict, dur: float) -> Path:
    out = TMP / f'shot-{tag}.mp4'
    src, is_still, credit = RL.resolve_shot(shot, vertical=True)
    ph = float(shot.get('phase', 2.0))
    if is_still:
        n = max(2, int(round(dur * FPS)))
        z0, z1 = (1.26, 1.02) if shot.get('push') else (1.05, 1.22)
        vf = (f"scale={W * 2}:{H * 2}:force_original_aspect_ratio=increase,"
              f"crop={W * 2}:{H * 2},"
              f"zoompan=z='{z0}+({z1}-{z0})*on/{n}':x='iw/2-(iw/zoom/2)':"
              f"y='ih/2-(ih/zoom/2)+14*sin(on/{n * 1.6:.2f})':d={n}:s={W}x{H}:fps={FPS},"
              f"eq=contrast=1.06:saturation=1.08:brightness=-0.02,setsar=1,format=yuv420p")
        RL.run([FF, '-v', 'error', '-y', '-i', str(src), '-vf', vf, '-frames:v', str(n),
                '-an', '-c:v', 'libx264', '-preset', 'veryfast', '-crf', '20',
                '-pix_fmt', 'yuv420p', str(out)])
    else:
        bw, bh = int(W * 1.12), int(H * 1.12)
        vf = (f"scale={bw}:{bh}:force_original_aspect_ratio=increase,crop={bw}:{bh},"
              f"crop={W}:{H}:x='(iw-{W})/2+{int(W * 0.02)}*sin(t/7+{ph})':"
              f"y='(ih-{H})/2+{int(H * 0.015)}*cos(t/9+{ph})',"
              f"eq=contrast=1.06:saturation=1.08:brightness=-0.02,fps={FPS},"
              f"setsar=1,format=yuv420p")
        RL.run([FF, '-v', 'error', '-y', '-stream_loop', '-1', '-t', f'{dur:.3f}',
                '-i', str(src), '-vf', vf, '-an', '-c:v', 'libx264',
                '-preset', 'veryfast', '-crf', '20', '-pix_fmt', 'yuv420p',
                '-r', str(FPS), str(out)])
    return out


def build_short(spec: dict, text: str) -> Path:
    key = spec['key']
    TMP.mkdir(parents=True, exist_ok=True)
    voice = build_voice(spec)
    total = RL.dur_of(voice)
    shots = spec['shots']
    stretch = total + XFADE * (len(shots) - 1)
    wsum = sum(s.get('w', 1.0) for s in shots)
    durs = [stretch * s.get('w', 1.0) / wsum for s in shots]

    files, credits = [], []
    for i, s in enumerate(shots):
        files.append(build_shot(f'{key}-{i}', s, durs[i]))
        credits.append(RL.resolve_shot(s, vertical=True)[2])

    cmd = [FF, '-v', 'error', '-y']
    for f in files:
        cmd += ['-i', str(f)]
    fl = []
    cur = '[0:v]'
    if len(files) > 1:
        acc = durs[0]
        prev = '[0:v]'
        for i in range(1, len(files)):
            lbl = f'[x{i}]'
            fl.append(f"{prev}[{i}:v]xfade=transition=fade:duration={XFADE}:"
                      f"offset={acc - XFADE:.3f}{lbl}")
            prev = lbl
            acc = acc + durs[i] - XFADE
        cur = prev

    starts, t = [], 0.0
    for d in durs[:-1]:
        starts.append(t)
        t += d - XFADE
    starts.append(t)

    ins_windows = []
    for k, ins in enumerate(spec.get('inserts') or []):
        rel = max(0.0, min(total * float(ins.get('at_frac', 0.4)), total - 1.0))
        d = min(float(ins.get('dur', 10.0)), total - rel - 0.4)
        ins_windows.append((rel, rel + d))
        idx = len(files) + k
        # landscape explainer -> sharp centre panel over a blurred copy
        cmd += ['-stream_loop', '-1', '-t', f'{d:.3f}', '-i', str(MOTION / ins['clip'])]
        fl.append(f"[{idx}:v]scale=1080:608:force_original_aspect_ratio=increase,"
                  f"crop=1080:608,setsar=1,setpts=PTS-STARTPTS+{rel:.3f}/TB[sharp{k}]")
        fl.append(f"[{idx}:v]scale=1080:1920:force_original_aspect_ratio=increase,"
                  f"crop=1080:1920,gblur=sigma=28,eq=brightness=-0.14:saturation=0.9,"
                  f"setsar=1,setpts=PTS-STARTPTS+{rel:.3f}/TB[soft{k}]")
        fl.append(f"[soft{k}][sharp{k}]overlay=0:656[pan{k}]")
        fl.append(f"{cur}[pan{k}]overlay=eof_action=pass:repeatlast=0:"
                  f"enable='between(t,{rel:.3f},{rel + d:.3f})'[b{k}]")
        cur = f'[b{k}]'

    hide = '+'.join(f'between(t,{a:.3f},{b:.3f})' for a, b in ins_windows)
    ena = f'not({hide})' if hide else '1'
    title = re.sub(r"[:'%]", ' ', spec['title'])
    chrome = [
        f"drawbox=x=0:y=0:w=iw:h=190:color=0x101B31@0.74:t=fill:enable='{ena}'",
        f"drawtext=fontfile={FONT}:text='RAAZVERSE':fontsize=62:fontcolor=0xF2B84B:"
        f"x=48:y=58:enable='{ena}'",
        f"drawbox=x=0:y=1490:w=iw:h=430:color=0x101B31@0.80:t=fill:enable='{ena}'",
        f"drawbox=x=48:y=1530:w='420*min(1,max(0,(t-0.2)/0.7))':h=9:color=0xF2B84B:"
        f"t=fill:enable='{ena}'",
        f"drawtext=fontfile={FONT}:text='{title}':fontsize=76:fontcolor=white:x=48:y=1570:"
        f"alpha='min(1,max(0,(t-0.25)/0.8))':enable='{ena}'",
        "vignette=PI/5,noise=alls=5:allf=t+u",
    ]
    for st, cr, dd in zip(starts, credits, durs):
        safe = re.sub(r"[:'\\%]", ' ', cr)
        chrome.append(f"drawtext=fontfile={FONT}:text='FOOTAGE  /  {safe}':fontsize=34:"
                      f"fontcolor=0xABD9EA:x=w-tw-48:y=104:"
                      f"enable='between(t,{st:.3f},{st + dd:.3f})*({ena})'")
    chrome.append(f"fade=t=in:st=0:d=0.30,format=yuv420p[v]")
    fl.append(f"{cur}{','.join(chrome)}")

    plate = TMP / f'{key}-plate.mp4'
    cmd += ['-filter_complex', ';'.join(fl), '-map', '[v]', '-an', '-t', f'{total:.3f}',
            '-r', str(FPS), '-c:v', 'libx264', '-preset', 'veryfast', '-crf', '20',
            '-pix_fmt', 'yuv420p', str(plate)]
    RL.run(cmd)

    # ---- audio
    mix = TMP / f'{key}-mix.wav'
    sfx = TMP / f'{key}-sfx.wav'
    RL.run([FF, '-v', 'error', '-y', '-i', str(EP1_AUDIO / 'whoosh.mp3'), '-i', str(voice),
            '-filter_complex',
            f'[0:a]aresample=48000,volume=0.5,adelay=0|0[w];'
            f'[1:a]aresample=48000,volume=1.0[v];'
            f'[w][v]amix=inputs=2:duration=first:normalize=0[mix]',
            '-map', '[mix]', '-t', f'{total:.3f}', '-c:a', 'pcm_s16le', str(sfx)])
    RL.run([FF, '-v', 'error', '-y', '-i', str(voice), '-stream_loop', '-1',
            '-i', str(EP1_AUDIO / 'mystery-bed.mp3'), '-i', str(sfx),
            '-filter_complex',
            '[0:a]aresample=48000,pan=stereo|c0=c0|c1=c0[voice];'
            '[1:a]aresample=48000,volume=0.26[bed];'
            '[bed][voice]sidechaincompress=threshold=0.028:ratio=9:attack=12:release=380[duck];'
            '[2:a]aresample=48000,pan=stereo|c0=c0|c1=c0[sfxs];'
            '[voice][duck][sfxs]amix=inputs=3:duration=first:dropout_transition=0:'
            'normalize=0[mix]',
            '-map', '[mix]', '-t', f'{total:.3f}', '-c:a', 'pcm_s16le', str(mix)])
    r = RL.run([FF, '-hide_banner', '-nostats', '-i', str(mix), '-af',
                'loudnorm=I=-14:TP=-1.5:LRA=11:print_format=json', '-f', 'null', '-'])
    st = json.loads(r.stderr[r.stderr.rfind('{'):r.stderr.rfind('}') + 1])

    ass = write_captions(key, text, total, voice)
    ln = ('loudnorm=I=-14:TP=-1.5:LRA=11:measured_I={input_i}:measured_TP={input_tp}:'
          'measured_LRA={input_lra}:measured_thresh={input_thresh}:'
          'offset={target_offset}:linear=true').format(**st)
    out = OUTDIR / f'{key}-FINAL-1080x1920.mp4'
    vf = (f"drawbox=x=0:y=1912:w='iw*min(1,t/{total})':h=8:color=0xF2B84B@0.85:t=fill,"
          f"ass={ass}:fontsdir={FONTS}")
    RL.run([FF, '-v', 'error', '-y', '-i', str(plate), '-i', str(mix), '-vf', vf,
            '-af', ln, '-c:v', 'libx264', '-preset', 'veryfast', '-crf', '21',
            '-pix_fmt', 'yuv420p', '-r', str(FPS), '-c:a', 'aac', '-b:a', '192k',
            '-ar', '48000', '-movflags', '+faststart', str(out)])
    chk = subprocess.run([FF, '-v', 'error', '-xerror', '-i', str(out), '-f', 'null', '-'],
                         capture_output=True, timeout=900)
    if chk.returncode:
        raise RuntimeError(f'{key} failed full decode')
    QC.mkdir(parents=True, exist_ok=True)
    for t in (1.0, total * 0.45, total - 1.5):
        RL.run([FF, '-v', 'error', '-y', '-ss', f'{t:.2f}', '-i', str(out),
                '-frames:v', '1', '-update', '1', str(QC / f'{key}-{t:05.1f}.jpg')])
    print(f'  {key} {total:.2f}s -> {out.name} {out.stat().st_size} bytes', flush=True)
    return out


def try_aligned_captions(key: str, text: str, total: float, voice):
    """Word-timed captions for the Short's own voice track; None -> the estimate below."""
    if voice is None or os.environ.get('CAPTIONS') == 'estimated':
        return None
    try:
        sys.path.insert(0, str(ROOT.parents[1] / 'scripts'))
        import align_captions as AC  # noqa: E402
        languages = ('en', 'hi') if os.environ.get('WHISPER_LANGUAGE', 'auto') == 'auto' \
            else (os.environ['WHISPER_LANGUAGE'],)
        best = None
        for lang in languages:
            res = AC.align_audio(voice, text, total,
                                 AC.load_transcriber(os.environ.get('WHISPER_MODEL', 'small'), lang),
                                 AC.MIN_COVERAGE)
            if best is None or res['coverage'] > best['coverage']:
                best = dict(res, language=lang)
            if res['ok']:
                break
        if not best['ok']:
            print(f'  captions: alignment coverage {best["coverage"]:.0%} below '
                  f'{AC.MIN_COVERAGE:.0%} -> estimate', flush=True)
            return None
        out = ROOT / 'captions' / f'{key}-ALIGNED.ass'
        AC.write_ass(best['cues'], out, 'short')
        print(f'  captions: word-timed, coverage {best["coverage"]:.0%} '
              f'({best["anchors"]}/{best["tokens"]} tokens, {best["language"]})', flush=True)
        return out
    except Exception as exc:  # noqa: BLE001
        print('  captions: alignment unavailable -> estimate;', exc, flush=True)
        return None


def write_captions(key: str, text: str, total: float, voice=None) -> Path:
    aligned = try_aligned_captions(key, text, total, voice)
    if aligned:
        return aligned
    sents = RL.split_sentences(text)
    weights = [max(6, len(s)) for s in sents]
    wsum = sum(weights)
    out = ROOT / 'captions' / f'{key}-ESTIMATED.ass'
    out.parent.mkdir(parents=True, exist_ok=True)

    def ts(x: float) -> str:
        x = max(0.0, x)
        return f'{int(x // 3600)}:{int((x % 3600) // 60):02d}:{x % 60:05.2f}'

    head = ['[Script Info]', 'ScriptType: v4.00+', 'PlayResX: 1080', 'PlayResY: 1920',
            'WrapStyle: 0', 'ScaledBorderAndShadow: yes', '', '[V4+ Styles]',
            'Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, '
            'OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, '
            'ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, '
            'MarginL, MarginR, MarginV, Encoding',
            'Style: Cap,Noto Sans Devanagari,68,&H00FFFFFF,&H00FFFFFF,&H96000000,'
            '&H96000000,1,0,0,0,100,100,0,0,1,3.0,1.4,2,60,60,450,1', '',
            '[Events]', 'Format: Layer, Start, End, Style, Name, MarginL, MarginR, '
            'MarginV, Effect, Text']
    body, t = [], 0.15
    span = max(0.5, total - 0.3)
    for s, w in zip(sents, weights):
        cd = span * w / wsum
        body.append(f'Dialogue: 0,{ts(t)},{ts(min(t + cd - 0.05, total))},Cap,,0,0,0,,{s}')
        t += cd
    out.write_text('\n'.join(head + body) + '\n', encoding='utf-8')
    return out


def main() -> int:
    texts = RL.narration_texts()
    for spec in SPECS:
        build_short(spec, texts[spec['scene']])
    return 0


if __name__ == '__main__':
    sys.exit(main())
