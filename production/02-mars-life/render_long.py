"""Render the long-form episode from real B-roll plus original motion graphics.

Stage A — every shot is normalised to 1920x1080 24 fps with a drift/zoom move and a
            matching colour grade (`final/_shots/`).
Stage B — shots inside a scene are cross-faded, then brand chrome, the animated
            lower-third and a per-shot footage credit are composited on top; full-frame
            original animations are overlaid at their cue (`final/_scenes/`).
Stage C — scenes are concatenated exactly, then script-aligned Devanagari captions, a
            global progress bar and the SFX/ambient mix are applied, loudness-normalised
            to -14 LUFS.

Nothing is invented at render time: a slot that is missing from `broll/manifest.json`
falls back to a clearly labelled original plate, and the fallback is listed in the
render report so the gap is visible instead of hidden.
"""
from __future__ import annotations

import json
import math
import os
import re
import subprocess
import sys
from pathlib import Path

import imageio_ffmpeg

ROOT = Path(__file__).resolve().parent
FF = imageio_ffmpeg.get_ffmpeg_exe()
W, H, FPS = 1920, 1080, 24
FONT = '/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf'
FONTS = ROOT.parent / '01-m87-black-hole' / 'fonts'
EP1_AUDIO = ROOT.parent / '01-m87-black-hole' / 'audio'
BROLL = ROOT / 'broll'
MOTION = ROOT / 'motion'
VOICE = ROOT / 'voice'
TMP = ROOT / 'final' / '_work'
OUT = ROOT / 'final' / 'mars-life-FINAL-1080p.mp4'
QC = ROOT / 'final' / 'qc'
STYLE = ("FontName=Noto Sans Devanagari,FontSize=42,PrimaryColour=&H00FFFFFF,"
         "OutlineColour=&H96000000,BorderStyle=1,Outline=2.4,Shadow=1.2,"
         "Alignment=2,MarginV=196")

PLAN = json.loads((ROOT / 'scenes.json').read_text(encoding='utf-8'))
XFADE = float(PLAN.get('transition', 0.6))
TAIL = float(PLAN.get('tail_pad', 0.55))


def run(cmd, timeout=3600):
    r = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout)
    if r.returncode:
        raise RuntimeError(f'ffmpeg failed ({r.returncode}):\n{r.stderr[-1500:]}')
    return r


def dur_of(path: Path) -> float:
    r = subprocess.run([FF, '-hide_banner', '-i', str(path)], capture_output=True, text=True)
    m = re.search(r'Duration: (\d+):(\d+):(\d+\.\d+)', r.stderr)
    if not m:
        raise RuntimeError(f'cannot read duration: {path}')
    h, mi, s = m.groups()
    return int(h) * 3600 + int(mi) * 60 + float(s)


# ------------------------------------------------------------------ narration text
def narration_texts() -> list[str]:
    """Pull the [NARRATOR] blocks out of script.md, in document order."""
    md = (ROOT / 'script.md').read_text(encoding='utf-8')
    blocks = []
    for chunk in re.split(r'^## ', md, flags=re.M)[1:]:
        if '[NARRATOR]' not in chunk:
            continue
        body = chunk.split('[NARRATOR]', 1)[1]
        body = re.split(r'\n\[[A-Z ]+\]', body)[0]
        blocks.append(' '.join(p.strip() for p in body.split('\n\n') if p.strip()))
    return blocks


def split_sentences(text: str) -> list[str]:
    parts = [p.strip() for p in re.split(r'(?<=[.!?])\s+', text) if p.strip()]
    out = []
    for p in parts:
        while len(p) > 78:
            cut = max(p.rfind(' ', 0, 78), 40)
            out.append(p[:cut].strip())
            p = p[cut:].strip()
        if p:
            out.append(p)
    return out


# ------------------------------------------------------------------ shot sources
def manifest_slots() -> dict:
    mf = BROLL / 'manifest.json'
    if not mf.exists():
        return {}
    return {s['slot']: s for s in json.loads(mf.read_text(encoding='utf-8'))['slots']}


SLOTS = manifest_slots()
MISSING: list[str] = []


def make_plate(name: str) -> Path:
    """Labelled original plate used when licensed footage for a slot is unavailable."""
    TMP.mkdir(parents=True, exist_ok=True)
    p = TMP / f'plate-{name}.png'
    if p.exists():
        return p
    from PIL import Image, ImageDraw, ImageFont
    img = Image.new('RGB', (1920, 1080), (10, 16, 32))
    d = ImageDraw.Draw(img)
    for y in range(1080):                      # vertical gradient
        v = int(10 + 22 * y / 1080)
        d.line([(0, y), (1920, y)], fill=(v, v + 8, v + 30))
    try:
        f = ImageFont.truetype(FONT, 58)
        f2 = ImageFont.truetype(FONT, 30)
    except OSError:
        f = f2 = ImageFont.load_default()
    # centred so the text survives the 1.3x opening zoom of the push move
    for text, fnt, fill, dy in (('ORIGINAL GRAPHIC PLATE', f, (242, 184, 75), -40),
                                (f'no licensed footage resolved for slot: {name}',
                                 f2, (171, 217, 234), 30)):
        box = d.textbbox((0, 0), text, font=fnt)
        d.text(((1920 - (box[2] - box[0])) / 2, 540 + dy), text, font=fnt, fill=fill)
    img.save(p)
    return p


def resolve_shot(shot: dict, vertical: bool = False):
    """Return (path, is_still, credit)."""
    if 'slot' in shot:
        entry = SLOTS.get(shot['slot'])
        if not entry or entry.get('status') != 'ok':
            if shot['slot'] not in MISSING:
                MISSING.append(shot['slot'])
            return make_plate(shot['slot']), True, 'ORIGINAL GRAPHIC'
        path = entry.get('local_vertical' if vertical else 'local_landscape') or \
            entry.get('local_landscape')
        # the normalised clips are gitignored: a manifest entry without a file on disk
        # must fall back to the labelled plate instead of failing the render
        if not path or not Path(path).exists():
            if shot['slot'] not in MISSING:
                MISSING.append(shot['slot'])
            return make_plate(shot['slot']), True, 'ORIGINAL GRAPHIC'
        return Path(path), entry.get('kind') == 'image', entry.get('credit') or 'NASA'
    if 'explainer' in shot:
        return MOTION / shot['explainer'], False, 'ORIGINAL ANIMATION'
    return make_plate('blank'), True, 'ORIGINAL GRAPHIC'


# ------------------------------------------------------------------ stage A: shots
def build_shot(tag: str, shot: dict, dur: float, vertical: bool = False) -> Path:
    TMP.mkdir(parents=True, exist_ok=True)
    out = TMP / f'shot-{tag}.mp4'
    src, is_still, credit = resolve_shot(shot, vertical)
    tw, th = (1080, 1920) if vertical else (W, H)
    ph = float(shot.get('phase', 1.0))
    push = bool(shot.get('push'))

    if is_still:
        n = max(2, int(round(dur * FPS)))
        z0, z1 = (1.30, 1.02) if push else (1.04, 1.24)
        vf = (f"scale={tw * 2}:{th * 2}:force_original_aspect_ratio=increase,"
              f"crop={tw * 2}:{th * 2},"
              f"zoompan=z='{z0}+({z1}-{z0})*on/{n}':"
              f"x='iw/2-(iw/zoom/2)+12*sin(on/{n * 1.7:.2f})':"
              f"y='ih/2-(ih/zoom/2)':d={n}:s={tw}x{th}:fps={FPS},"
              f"eq=contrast=1.06:saturation=1.06:brightness=-0.02,setsar=1,format=yuv420p")
        cmd = [FF, '-v', 'error', '-y', '-i', str(src), '-vf', vf, '-frames:v', str(n),
               '-an', '-c:v', 'libx264', '-preset', 'veryfast', '-crf', '20',
               '-pix_fmt', 'yuv420p', str(out)]
        run(cmd)
    else:
        big_w, big_h = int(tw * 1.14), int(th * 1.14)
        vf = (f"scale={big_w}:{big_h}:force_original_aspect_ratio=increase,"
              f"crop={big_w}:{big_h},"
              f"crop={tw}:{th}:x='(iw-{tw})/2+{int(tw * 0.02)}*sin(t/7+{ph})':"
              f"y='(ih-{th})/2+{int(th * 0.02)}*cos(t/9+{ph})',"
              f"eq=contrast=1.06:saturation=1.06:brightness=-0.02,fps={FPS},"
              f"setsar=1,format=yuv420p")
        cmd = [FF, '-v', 'error', '-y', '-stream_loop', '-1', '-t', f'{dur:.3f}',
               '-i', str(src), '-vf', vf, '-an', '-c:v', 'libx264',
               '-preset', 'veryfast', '-crf', '20', '-pix_fmt', 'yuv420p',
               '-r', str(FPS), str(out)]
        run(cmd)
    return out


# ------------------------------------------------------------------ stage B: scenes
def build_scene(scene: dict, scene_dur: float, shots: list[dict], voice_dur: float) -> Path:
    n = scene['n']
    out = TMP / f'scene-{n:02}.mp4'
    total = scene_dur + XFADE * (len(shots) - 1)
    wsum = sum(s.get('w', 1.0) for s in shots)
    durs = [total * s.get('w', 1.0) / wsum for s in shots]

    files = []
    credits = []
    for i, s in enumerate(shots):
        files.append(build_shot(f'{n:02}-{i}', s, durs[i]))
        _, _, cr = resolve_shot(s)
        credits.append(cr)

    cmd = [FF, '-v', 'error', '-y']
    for f in files:
        cmd += ['-i', str(f)]
    f = []
    if len(files) == 1:
        cur = '[0:v]'
    else:
        prev = '[0:v]'
        acc = durs[0]
        for i in range(1, len(files)):
            off = acc - XFADE
            lbl = f'[x{i}]'
            f.append(f"{prev}[{i}:v]xfade=transition=fade:duration={XFADE}:"
                     f"offset={off:.3f}{lbl}")
            prev = lbl
            acc = acc + durs[i] - XFADE
        cur = prev

    # shot windows for the per-shot footage credit
    starts, t = [], 0.0
    for d in durs[:-1]:
        starts.append(t)
        t += d - XFADE
    starts.append(t)

    ins_windows = []
    inserts = scene.get('inserts') or []
    rel_list = []
    for ins in inserts:
        frac = ins.get('at_frac')
        at = ins.get('at')
        rel = scene_dur * frac if frac is not None else (at if at is not None else scene_dur * 0.4)
        d = min(float(ins.get('dur', 10.0)), scene_dur - 0.5)
        rel = max(0.0, min(rel, scene_dur - d))
        rel_list.append((rel, d))
        ins_windows.append((rel, rel + d))

    hide = '+'.join(f'between(t,{a:.3f},{b:.3f})' for a, b in ins_windows)
    ena = f'not({hide})' if hide else '1'

    for k, (clip, rel, d) in enumerate([(i['clip'], r, dd) for i, r, dd in
                                        zip(inserts, [x[0] for x in rel_list],
                                            [x[1] for x in rel_list])]):
        idx = len(files) + k
        cmd += ['-stream_loop', '-1', '-t', f'{d:.3f}', '-i', str(MOTION / clip)]
        f.append(f"[{idx}:v]scale=1920:1080:force_original_aspect_ratio=increase,"
                 f"crop=1920:1080,setsar=1,setpts=PTS-STARTPTS+{rel:.3f}/TB[ins{k}]")
        f.append(f"{cur}[ins{k}]overlay=eof_action=pass:repeatlast=0:"
                 f"enable='between(t,{rel:.3f},{rel + d:.3f})'[b{k}]")
        cur = f'[b{k}]'

    # brand chrome + animated lower third, hidden while a full-frame insert plays
    def safe(s: str) -> str:
        return re.sub(r"[:'\\%]", ' ', s)

    chrome = [
        f"drawbox=x=0:y=0:w=iw:h=104:color=0x101B31@0.74:t=fill:enable='{ena}'",
        f"drawbox=x=0:y=912:w=iw:h=168:color=0x101B31@0.80:t=fill:enable='{ena}'",
        f"drawtext=fontfile={FONT}:text='RAAZVERSE':fontsize=38:fontcolor=0xF2B84B:"
        f"x=68:y=32:enable='{ena}'",
        f"drawbox=x=68:y=938:w='300*min(1,max(0,(t-0.2)/0.7))':h=6:color=0xF2B84B:"
        f"t=fill:enable='{ena}'",
        f"drawtext=fontfile={FONT}:text='{safe(scene['title'])}':fontsize=44:fontcolor=white:"
        f"x=68:y=958:alpha='min(1,max(0,(t-0.25)/0.8))':enable='{ena}'",
        "vignette=PI/5,noise=alls=5:allf=t+u",
    ]
    for k, (st, cr) in enumerate(zip(starts, credits)):
        end = st + durs[k]
        chrome.append(
            f"drawtext=fontfile={FONT}:text='FOOTAGE  /  {safe(cr)}':fontsize=24:"
            f"fontcolor=0xABD9EA:x=w-tw-65:y=42:"
            f"enable='between(t,{st:.3f},{end:.3f})*({ena})'")
    chrome.append(f"fade=t=in:st=0:d=0.30,fade=t=out:st={scene_dur - 0.30:.3f}:d=0.30,"
                  f"format=yuv420p[v]")
    f.append(f"{cur}{','.join(chrome)}")
    cmd += ['-filter_complex', ';'.join(f), '-map', '[v]', '-an',
            '-t', f'{scene_dur:.3f}', '-r', str(FPS), '-c:v', 'libx264',
            '-preset', 'veryfast', '-crf', '20', '-pix_fmt', 'yuv420p', str(out)]
    run(cmd)
    print(f'  scene {n:02} {scene["name"]} {scene_dur:.2f}s', flush=True)
    return out


# ------------------------------------------------------------------ audio
def build_audio(voices: list[Path], durs: list[float], total: float) -> Path:
    TMP.mkdir(parents=True, exist_ok=True)
    # narration laid end to end, padded/trimmed to each scene's exact length
    parts = []
    for i, (sf, d) in enumerate(zip(voices, durs)):
        p = TMP / f'voice-{i:02}.wav'
        run([FF, '-v', 'error', '-y', '-i', str(sf), '-af',
             f'aresample=48000,apad=whole_dur={d:.3f},atrim=0:{d:.3f},'
             f'pan=stereo|c0=c0|c1=c0', '-c:a', 'pcm_s16le', str(p)])
        parts.append(p)
    lst = TMP / 'voice-concat.txt'
    lst.write_text(''.join(f"file '{p}'\n" for p in parts))
    voice = TMP / 'voice.wav'
    run([FF, '-v', 'error', '-y', '-f', 'concat', '-safe', '0', '-i', str(lst),
         '-c', 'copy', str(voice)])

    sfx = TMP / 'sfx.wav'
    cmd = [FF, '-v', 'error', '-y']
    cues = []
    acc = 0.0
    for d in durs[1:]:
        acc += d
        cues.append((EP1_AUDIO / 'whoosh.mp3', acc, 0.5))
    acc = 0.0
    for i, d in enumerate(durs):
        acc += d
        if i == 4:      # into the Cheyava Falls reveal
            cues.append((EP1_AUDIO / 'riser.wav', acc - 3.2, 0.55))
            cues.append((EP1_AUDIO / 'soft-impact.mp3', acc - 0.05, 0.7))
        if i == 7:      # the cancellation beat
            cues.append((EP1_AUDIO / 'soft-impact.mp3', acc - 0.05, 0.75))
        if i == 9:      # final card
            cues.append((EP1_AUDIO / 'soft-impact.mp3', max(0.0, acc - 2.0), 0.6))
    n_in = 0
    for path, at, vol in cues:
        cmd += ['-i', str(path)]
        n_in += 1
    fl = []
    for i, (_, at, vol) in enumerate(cues):
        fl.append(f'[{i}:a]aresample=48000,adelay={int(at * 1000)}|{int(at * 1000)},'
                  f'volume={vol}[s{i}]')
    fl.append(''.join(f'[s{i}]' for i in range(n_in)) +
              f'amix=inputs={n_in}:normalize=0:duration=longest,'
              f'apad=whole_dur={total:.3f}[sfx]')
    cmd += ['-filter_complex', ';'.join(fl), '-map', '[sfx]', '-t', f'{total:.3f}',
            '-c:a', 'pcm_s16le', str(sfx)]
    run(cmd)

    mix = TMP / 'mix.wav'
    run([FF, '-v', 'error', '-y', '-i', str(voice), '-stream_loop', '-1',
         '-i', str(EP1_AUDIO / 'mystery-bed.mp3'), '-i', str(sfx),
         '-filter_complex',
         '[0:a]aresample=48000,pan=stereo|c0=c0|c1=c0[voice];'
         '[1:a]aresample=48000,volume=0.30[bed];'
         '[bed][voice]sidechaincompress=threshold=0.028:ratio=9:attack=12:release=380[duck];'
         '[2:a]aresample=48000,pan=stereo|c0=c0|c1=c0[sfxs];'
         '[voice][duck][sfxs]amix=inputs=3:duration=first:dropout_transition=0:'
         'normalize=0[mix]',
         '-map', '[mix]', '-t', f'{total:.3f}', '-c:a', 'pcm_s16le', str(mix)])
    r = run([FF, '-hide_banner', '-nostats', '-i', str(mix), '-af',
             'loudnorm=I=-14:TP=-1.5:LRA=11:print_format=json', '-f', 'null', '-'])
    stats = json.loads(r.stderr[r.stderr.rfind('{'):r.stderr.rfind('}') + 1])
    return mix, stats


# ------------------------------------------------------------------ captions
CAPTIONS_SOURCE = {'value': 'estimated'}


def aligned_captions(texts: list[str], voice_durs: list[float]):
    """Word-timed captions, used only when made from this exact script and audio.

    `scripts/align_captions.py` writes long-ALIGNED.ass plus a report carrying the hash of
    the narration texts and voice durations. A stale or weak alignment is ignored and the
    estimate below is used instead, so the render never silently drifts from the audio.
    """
    rep = ROOT / 'captions' / 'long-ALIGNED.json'
    ass = ROOT / 'captions' / 'long-ALIGNED.ass'
    if os.environ.get('CAPTIONS') == 'estimated' or not (rep.exists() and ass.exists()):
        return None
    try:
        report = json.loads(rep.read_text(encoding='utf-8'))
        sys.path.insert(0, str(ROOT.parents[1] / 'scripts'))
        import align_captions as AC  # noqa: E402
        if report.get('ok') and report.get('episode_hash') == AC.episode_hash(texts, voice_durs):
            print(f"  captions: word-timed, {report['aligned_scenes']}/{report['scenes']} scenes "
                  f"aligned, coverage {report['overall_coverage']:.0%}", flush=True)
            return ass
        print('  captions: aligned file is stale (script or voice changed) -> estimate', flush=True)
    except Exception as exc:  # noqa: BLE001
        print('  captions: aligned file unusable ->', exc, flush=True)
    return None


def build_captions(durs: list[float], total: float, voice_durs: list[float] | None = None) -> Path:
    texts = narration_texts()
    if voice_durs:
        aligned = aligned_captions(texts, voice_durs)
        if aligned:
            CAPTIONS_SOURCE['value'] = 'aligned'
            return aligned
    cues = []
    clock = 0.0
    for i, d in enumerate(durs):
        body = texts[i] if i < len(texts) else ''
        sents = split_sentences(body)
        if not sents:
            clock += d
            continue
        span = max(0.5, d - 0.25)
        weights = [max(6, len(s)) for s in sents]
        wsum = sum(weights)
        t = clock + 0.10
        for s, w in zip(sents, weights):
            cd = span * w / wsum
            cues.append((t, min(t + cd - 0.06, clock + d), s))
            t += cd
        clock += d
    out = ROOT / 'captions' / 'long-ESTIMATED.ass'
    out.parent.mkdir(parents=True, exist_ok=True)

    def ts(x: float) -> str:
        x = max(0.0, x)
        h = int(x // 3600)
        m = int((x % 3600) // 60)
        s = x % 60
        return f'{h}:{m:02d}:{s:05.2f}'

    head = [f'[Script Info]', 'ScriptType: v4.00+', 'PlayResX: 1920', 'PlayResY: 1080',
            'WrapStyle: 0', 'ScaledBorderAndShadow: yes', '', '[V4+ Styles]',
            'Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, '
            'OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, '
            'ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, '
            'Alignment, MarginL, MarginR, MarginV, Encoding',
            'Style: Cap,Noto Sans Devanagari,42,&H00FFFFFF,&H00FFFFFF,&H96000000,'
            '&H96000000,1,0,0,0,100,100,0,0,1,2.4,1.2,2,60,60,196,1', '', '[Events]',
            'Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, '
            'Effect, Text']
    body = [f'Dialogue: 0,{ts(a)},{ts(b)},Cap,,0,0,0,,{txt}' for a, b, txt in cues]
    out.write_text('\n'.join(head + body) + '\n', encoding='utf-8')
    print(f'  captions: {len(cues)} cues -> {out}', flush=True)
    return out


# ------------------------------------------------------------------ main
def main() -> int:
    scenes = PLAN['scenes']
    TMP.mkdir(parents=True, exist_ok=True)
    (ROOT / 'final').mkdir(parents=True, exist_ok=True)
    QC.mkdir(parents=True, exist_ok=True)

    voice_durs, scene_durs = [], []
    for s in scenes:
        vd = dur_of(VOICE / s['voice'])
        voice_durs.append(vd)
        scene_durs.append(round(vd + TAIL, 3))
    total = round(sum(scene_durs), 3)
    print('scene durations:', [f'{d:.2f}' for d in scene_durs], 'total', total, flush=True)

    scene_files = []
    for i, s in enumerate(scenes):
        sp = TMP / f"scene-{s['n']:02}.mp4"
        if os.environ.get('REUSE_SCENES') == '1' and sp.exists():
            print(f'  scene {s["n"]:02} reused', flush=True)
            scene_files.append(sp)
            continue
        scene_files.append(build_scene(s, scene_durs[i], s['shots'], voice_durs[i]))

    lst = TMP / 'concat.txt'
    lst.write_text(''.join(f"file '{p}'\nduration {d:.3f}\n"
                           for p, d in zip(scene_files, scene_durs)))
    base = TMP / 'base.mp4'
    run([FF, '-v', 'error', '-y', '-f', 'concat', '-safe', '0', '-i', str(lst),
         '-c', 'copy', '-movflags', '+faststart', str(base)])

    ass = build_captions(scene_durs, total, voice_durs)
    mix, st = build_audio([VOICE / s['voice'] for s in scenes], scene_durs, total)
    ln = ('loudnorm=I=-14:TP=-1.5:LRA=11:measured_I={input_i}:measured_TP={input_tp}:'
          'measured_LRA={input_lra}:measured_thresh={input_thresh}:'
          'offset={target_offset}:linear=true').format(**st)
    vf = (f"drawbox=x=0:y=1072:w='iw*min(1,t/{total})':h=8:color=0xF2B84B@0.85:t=fill,"
          f"ass={ass}:fontsdir={FONTS}")
    run([FF, '-v', 'error', '-y', '-i', str(base), '-i', str(mix), '-vf', vf,
         '-af', ln, '-c:v', 'libx264', '-preset', 'veryfast', '-crf', '23',
         '-pix_fmt', 'yuv420p', '-r', str(FPS), '-c:a', 'aac', '-b:a', '192k',
         '-ar', '48000', '-movflags', '+faststart', str(OUT)])

    chk = subprocess.run([FF, '-v', 'error', '-xerror', '-i', str(OUT), '-f', 'null', '-'],
                         capture_output=True, timeout=1800)
    if chk.returncode:
        raise RuntimeError('final failed full decode')
    for t in (2, total * 0.25, total * 0.5, total * 0.75, total - 3):
        run([FF, '-v', 'error', '-y', '-ss', f'{t:.2f}', '-i', str(OUT),
             '-frames:v', '1', '-update', '1', str(QC / f'long-{t:06.1f}.jpg')])
    r = run([FF, '-hide_banner', '-nostats', '-i', str(OUT), '-af',
             'ebur128=peak=true', '-f', 'null', '-'])
    print(r.stderr[r.stderr.rfind('Summary:'):][:260], flush=True)
    report = {'total': total, 'scene_durs': scene_durs, 'missing_slots': MISSING,
              'captions': CAPTIONS_SOURCE['value'], 'size': OUT.stat().st_size}
    (ROOT / 'final' / 'render-report.json').write_text(
        json.dumps(report, indent=1), encoding='utf-8')
    print('MISSING SLOTS:', MISSING or 'none', flush=True)
    print(OUT, OUT.stat().st_size, 'bytes; full decode OK', flush=True)
    return 0


if __name__ == '__main__':
    sys.exit(main())
