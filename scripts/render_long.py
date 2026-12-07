"""Render the long-form episode: scenes, auto-editing, word-timed captions, one music bed.

One renderer for every episode, driven by `scenes.json`, so a new episode is a content task
and not a code task. It reuses the shot builders, the exact frame plan, the phrase timing and
the QC helpers from `render_short.py`, which is where the hard-won fixes live; the only
things this file adds are the landscape layout and the scene structure.

    python scripts/render_long.py --episode production/04-something --render
    python scripts/render_long.py --episode production/04-something --align

`scenes.json`:

    {
      "title": "...", "mood": "mystery", "tail_pad": 0.55, "transition": 0.5,
      "max_still": 3.0,
      "pool": ["slot-a", "slot-b"],                  # optional: restrict auto-editing
      "scenes": [
        {"n": 1, "voice": "voice/long-01.mp3", "heading": "The hook",
         "shots": [ ... ],                            # optional; auto-generated when absent
         "callouts": [{"text": "49 SAAL", "at_text": "49 saal", "dur": 2.4}],
         "sfx": [{"kind": "riser", "at_text": "14 November", "lead": 2.4}]}
      ]
    }

A scene without `shots` is edited automatically: the episode's resolved slots are cycled with
varied camera moves and transitions, cut to the length of that scene's narration, and held to
the same 3-second rule as the Shorts. That is what makes a hundred videos possible without
hand-writing a hundred shot lists, and it is also what keeps the edit from repeating itself:
the move and the transition are chosen from a rotating pattern, never the same twice in a row.
"""
from __future__ import annotations

import argparse
import json
import os
import re
import subprocess
import sys
import traceback
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import align_captions as AC  # noqa: E402
import render_short as RS  # noqa: E402

W, H, FPS = 1920, 1080, 24
ROOT = Path(__file__).resolve().parent.parent
FF = RS.FF
FONT = RS.FONT
GOLD, SKY = RS.GOLD, RS.SKY
FONTS_DIR = RS.FONTS_DIR
AUDIO = RS.AUDIO
BED_MOODS = RS.BED_MOODS
SFX_FILES = RS.SFX_FILES

# Auto-editing patterns. Rotating through these instead of repeating one is what keeps a
# generated edit from feeling generated.
# seconds, before scaling. Nothing above 2.8 s: after fit_durations stretches the list to the
# narration (plus transition overlaps) every shot has to stay under the 3-second rule.
SHOT_PATTERN = [2.5, 2.4, 2.2, 2.5, 2.0, 2.5, 2.4, 2.2]
MOVE_PATTERN = ['push', 'panl', 'punch', 'pull', 'tiltup', 'drift', 'panr', 'tiltdown']
TRANSITION_PATTERN = ['cut', 'cut', 'wipeleft', 'cut', 'fade', 'cut', 'slideup', 'cut',
                      'zoomin', 'cut', 'smoothleft', 'cut', 'circleopen', 'cut', 'radial']
VIDEO_FOCUS = ['center', 'upper', 'left', 'right', 'top', 'bottom']


def load_scenes(episode: Path) -> dict:
    plan = json.loads((episode / 'scenes.json').read_text(encoding='utf-8'))
    scenes = plan.get('scenes') or []
    if not scenes:
        raise RuntimeError('scenes.json has no scenes')
    if len({s['n'] for s in scenes}) != len(scenes):
        raise RuntimeError('duplicate scene numbers in scenes.json')
    for i, s in enumerate(scenes):
        # `voice` is a file name inside voice/, the same convention align_captions uses
        if not (episode / 'voice' / s['voice']).exists():
            raise RuntimeError(f"scene {i} voice is missing: voice/{s['voice']}")
        for shot in s.get('shots') or []:
            if shot.get('move') and shot['move'] not in RS.MOVES:
                raise RuntimeError(f"unknown move {shot['move']!r} in scene {s['n']}")
            if shot.get('x') and shot['x'] not in RS.TRANSITIONS:
                raise RuntimeError(f"unknown transition {shot['x']!r} in scene {s['n']}")
    if plan.get('mood', 'mystery') not in BED_MOODS:
        raise RuntimeError(f"unknown mood {plan.get('mood')!r}")
    return plan


def auto_shots(scene_dur: float, pool: list[str], seed: int, kinds: dict) -> list[dict]:
    """Edit a scene automatically: fill its narration with varied shots from the slot pool."""
    if not pool:
        raise RuntimeError('no footage slots resolved, so there is nothing to edit with')
    shots, i, used = [], 0, 0
    # Aim for the pattern's average, then let fit_durations scale the whole list to the
    # exact narration length; the 3-second rule is re-checked on the final frame counts.
    total = sum(SHOT_PATTERN)
    approx = max(4, int(round(scene_dur / (total / len(SHOT_PATTERN)))))
    # never fewer shots than the 3-second rule allows, with headroom for the stretch
    # transitions and xfade slack stretch the list by up to ~10%, so plan for 2.2 s a shot
    approx = max(approx, int(-(-scene_dur // 2.2)))
    while len(shots) < approx:
        slot = pool[used % len(pool)]
        move = MOVE_PATTERN[(seed + i) % len(MOVE_PATTERN)]
        x = TRANSITION_PATTERN[(seed * 3 + i) % len(TRANSITION_PATTERN)]
        shot = {'slot': slot, 'dur': SHOT_PATTERN[(seed + i) % len(SHOT_PATTERN)],
                'move': move, 'x': x}
        if kinds.get(slot) == 'video':
            shot.pop('move')
            shot['start'] = round((seed * 7 + i * 11) % 40, 1)
            shot['speed'] = 1.0
            shot['focus'] = VIDEO_FOCUS[(seed + i) % len(VIDEO_FOCUS)]
            shot['phase'] = (seed + i) % 5 * 0.7
        shots.append(shot)
        used += 1
        i += 1
    return shots


def long_cues(episode: Path, scenes: list, texts: list):
    """Word-timed cues for the whole episode, only when the recorded hash matches."""
    capdir = episode / 'captions'
    ass, rep = capdir / 'long-ALIGNED.ass', capdir / 'long-ALIGNED.json'
    if not (ass.exists() and rep.exists()):
        return None
    report = json.loads(rep.read_text(encoding='utf-8'))
    durs = [RS.dur_of(episode / 'voice' / s['voice']) for s in scenes]
    if not report.get('ok') or report.get('episode_hash') != AC.episode_hash(texts[:len(scenes)], durs):
        return None
    cues = []
    for line in ass.read_text(encoding='utf-8').splitlines():
        if line.startswith('Dialogue:'):
            f = line.split(',', 9)
            cues.append([RS._parse_ts(f[1]), RS._parse_ts(f[2]), f[9]])
    return cues or None


def resolve_landscape(shot: dict, slots: dict, tmp: Path):
    """Like render_short.resolve_shot, but it prefers the landscape copy of a slot."""
    entry = slots.get(shot.get('slot', ''))
    if entry and entry.get('status') == 'ok':
        land = entry.get('local_landscape')
        if land and Path(land).exists():
            return Path(land), entry.get('kind') == 'image', entry.get('credit') or 'NASA', \
                str(shot.get('label') or ''), entry.get('nasa_id', '')
    return RS.resolve_shot(shot, slots, tmp)


def build_scene(episode: Path, plan: dict, scene: dict, slots: dict, kinds: dict,
                pool: list[str], tmp: Path, index: int) -> dict:
    """One scene: exact frames, its own xfade chain, chrome, no audio."""
    key = f's{index:02d}'
    voice_src = episode / 'voice' / scene['voice']
    voice_dur = RS.dur_of(voice_src)
    # the same scene length align_captions used when it timed the cues
    scene_dur = round(voice_dur + float(plan.get('tail_pad', 0.55)), 3)

    shots = scene.get('shots') or auto_shots(scene_dur, pool, seed=index * 5 + scene['n'], kinds=kinds)
    durs = RS.fit_durations(shots, scene_dur)
    nframes, xframes = RS.frame_plan(shots, durs, scene_dur)

    files, credits, labels, missing, report_shots = [], [], [], [], []
    max_still = 0.0
    for i, (sh, n) in enumerate(zip(shots, nframes)):
        src, is_still, credit, label, nasa_id = resolve_landscape(sh, slots, tmp)
        if is_still:
            if n / FPS > RS.MAX_STILL + 1e-6:
                raise RuntimeError(f'scene {index} shot {sh.get("slot")!r} would run {n / FPS:.2f}s; '
                                   f'a still may not exceed {RS.MAX_STILL}s')
            max_still = max(max_still, n / FPS)
        tag = f'{key}-{i}'
        files.append(RS.build_still(tag, sh, n, src, tmp) if is_still else RS.build_video(tag, sh, n, src, tmp))
        credits.append(credit)
        labels.append(label)
        if credit == 'ORIGINAL GRAPHIC':
            missing.append(sh.get('slot', ''))
        report_shots.append({'i': i, 'slot': sh.get('slot'), 'nasa_id': nasa_id, 'still': is_still,
                             'dur': round(n / FPS, 2), 'x': sh.get('x', 'cut'),
                             'move': sh.get('move') if is_still else None,
                             'credit': credit, 'label': label})

    cmd = [FF, '-v', 'error', '-y']
    for f in files:
        cmd += ['-i', str(f)]
    fl, prev, cum, starts = [], '[0:v]', nframes[0], [0.0]
    for i in range(1, len(files)):
        off = cum - xframes[i] - 1
        if off < 1:
            raise RuntimeError(f'scene {index} transition {i} has no room')
        trans = 'fade' if shots[i].get('x', 'cut') == 'cut' else shots[i]['x']
        lbl = f'[x{i}]'
        fl.append(f"{prev}[{i}:v]xfade=transition={trans}:duration={xframes[i] / FPS:.6f}:"
                  f"offset={off / FPS:.6f}{lbl}")
        prev, cum = lbl, off + nframes[i]
        starts.append(off / FPS)
    if abs(cum / FPS - scene_dur) > 0.3:
        raise RuntimeError(f'scene {index} picture is {cum / FPS:.2f}s, narration {scene_dur:.2f}s')
    durs = [n / FPS for n in nframes]

    heading = re.sub(r"[:'%]", ' ', str(scene.get('heading', ''))).strip()
    chrome = [
        f"drawbox=x=0:y=0:w=iw:h=118:color=0x101B31@0.74:t=fill",
        f"drawtext=fontfile={FONT}:text='RAAZVERSE':fontsize=46:fontcolor={GOLD}:x=44:y=30",
        "vignette=PI/5,noise=alls=4:allf=t+u",
    ]
    for st, cr, lab, dd, s in zip(starts, credits, labels, durs, shots):
        if s.get('x', 'cut') == 'cut':
            chrome.append(f"drawbox=x=0:y=0:w=iw:h=ih:color=white@0.16:t=fill:enable='between(t,{st:.3f},{st + 0.04:.3f})'")
        safe = re.sub(r"[:'\\\\%]", ' ', f'FOOTAGE / {cr}' + (f' - {lab}' if lab else ''))
        chrome.append(f"drawtext=fontfile={FONT}:text='{safe}':fontsize=24:fontcolor={SKY}:"
                      f"x=w-tw-44:y=74:enable='between(t,{st:.3f},{st + dd:.3f})'")
    if heading:
        h = re.sub(r"[:'%]", ' ', heading)
        chrome.append(f"drawbox=x=44:y=742:w='min(820,60+16*{len(h)})':h=64:color=0x101B31@0.82:t=fill:"
                      f"enable='lt(t,4.6)'")
        chrome.append(f"drawtext=fontfile={FONT}:text='{h}':fontsize=40:fontcolor={GOLD}:x=68:y=756:"
                      f"alpha='max(0,min(1,(4.6-t)/0.4))':enable='lt(t,4.6)'")
    chrome.append('format=yuv420p[v]')
    fl.append(f"{prev}{','.join(chrome)}")
    out = tmp / f'{key}.mp4'
    run(cmd + ['-filter_complex', ';'.join(fl), '-map', '[v]', '-an', '-t', f'{scene_dur:.3f}',
               '-r', str(FPS), '-c:v', 'libx264', '-preset', 'veryfast', '-crf', '20',
               '-pix_fmt', 'yuv420p', str(out)])
    for f in files:
        f.unlink(missing_ok=True)
    return {'key': key, 'n': index, 'name': scene.get('name', ''), 'path': str(out), 'dur': scene_dur,
            'voice_dur': voice_dur,
            'shots': report_shots, 'max_still_s': round(max_still, 2), 'missing': missing,
            'starts': starts, 'credits': sorted(set(credits)), 'auto': not scene.get('shots')}


def run(cmd, timeout=7200):
    r = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout)
    if r.returncode:
        raise RuntimeError(f'ffmpeg failed ({r.returncode}):\n{r.stderr[-2000:]}')
    return r


def build_long(episode: Path, plan: dict, slots: dict) -> dict:
    """Render the whole episode. The shot builders in render_short read its W and H when they
    build each shot, so they are switched to landscape here, for this call only."""
    key = 'long'
    tmp = episode / 'final' / f'_{key}'
    outdir = episode / 'final'
    qc = outdir / 'qc'
    tmp.mkdir(parents=True, exist_ok=True)
    qc.mkdir(parents=True, exist_ok=True)
    for stale in tmp.glob('*.mp4'):
        stale.unlink()
    previous = (RS.W, RS.H, RS.MAX_STILL)
    RS.W, RS.H = W, H
    try:
        return _build_long(episode, plan, slots, key, tmp, outdir, qc)
    finally:
        RS.W, RS.H, RS.MAX_STILL = previous


def _build_long(episode: Path, plan: dict, slots: dict, key: str, tmp: Path, outdir: Path,
                qc: Path) -> dict:

    scenes = plan['scenes']
    texts = AC.narration_texts(episode / 'script.md')
    if len(texts) < len(scenes):
        raise RuntimeError(f'script.md has {len(texts)} narration blocks, plan has {len(scenes)} scenes')
    RS.MAX_STILL = float(plan.get('max_still', RS.MAX_STILL))
    kinds = {k: v.get('kind') for k, v in slots.items()}
    pool = [p for p in (plan.get('pool') or list(slots)) if slots.get(p, {}).get('status') == 'ok']

    built = [build_scene(episode, plan, s, slots, kinds, pool, tmp, i)
             for i, s in enumerate(scenes)]
    total = sum(b['dur'] for b in built)

    # ---- captions: one ASS for the whole episode, cues already in global time
    capdir = episode / 'captions'
    capdir.mkdir(parents=True, exist_ok=True)
    cues = long_cues(episode, scenes, texts)
    if cues:
        base_ass, cap_source = capdir / 'long-ALIGNED.ass', 'aligned'
    else:
        base_ass, cap_source = capdir / 'long-ESTIMATED.ass', 'estimated'
        clock, est = 0.0, []
        for i, b in enumerate(built):
            t = texts[i]
            for a, e, txt in RS.estimated_cues(t, b['dur']):
                est.append([clock + a, clock + e, txt])
            clock += b['dur']
        cues = est
        AC.write_ass(cues, base_ass, 'long')

    # callouts and planned sfx are placed by spoken phrase, inside their own scene
    callouts, sfx_plan = [], []
    off = 0.0
    for i, (s, b) in enumerate(zip(scenes, built)):
        local = [[max(0.0, a - off), max(0.0, e - off), t] for a, e, t in cues
                 if off <= a < off + b['dur']]
        script = texts[i]
        for c in s.get('callouts') or []:
            at = float(c['at']) if 'at' in c else RS.time_of_phrase(local, c['at_text'], script, b['dur'])
            callouts.append({'text': str(c['text']), 'sub': str(c.get('sub', '')),
                             'at': round(off + at, 3), 'dur': float(c.get('dur', 2.6))})
        for ev in s.get('sfx') or []:
            at = float(ev['at']) if 'at' in ev else RS.time_of_phrase(local, ev['at_text'], script, b['dur'])
            at = max(0.0, off + at - float(ev.get('lead', 0.0)))
            sfx_plan.append({'kind': ev['kind'], 'at': round(at, 3),
                             'volume': float(ev.get('volume', 0.5)), 'lead': float(ev.get('lead', 0.0))})
        off += b['dur']

    # ---- picture: scenes concatenated exactly (hard cuts; a whoosh marks each new scene)
    ccmd = [FF, '-v', 'error', '-y']
    for b in built:
        ccmd += ['-i', b['path']]
    plate = tmp / 'plate.mp4'
    run(ccmd + ['-filter_complex', ''.join(f'[{i}:v]' for i in range(len(built))) +
                f'concat=n={len(built)}:v=1:a=0[v]', '-map', '[v]', '-an',
                '-c:v', 'libx264', '-preset', 'veryfast', '-crf', '20', '-pix_fmt', 'yuv420p',
                '-r', str(FPS), str(plate)])

    # ---- audio: narration per scene padded to its scene length, bed ducked, sparse effects
    mood = plan.get('mood', 'mystery')
    bed_file = AUDIO / f'bed-{mood}.mp3'
    if not bed_file.exists():
        raise RuntimeError(f'{bed_file} is missing: run `python scripts/make_audio.py --out audio` first')
    acmd = [FF, '-v', 'error', '-y']
    for s, b in zip(scenes, built):
        acmd += ['-i', str(episode / 'voice' / s['voice'])]
    acmd += ['-stream_loop', '-1', '-i', str(bed_file)]
    af = []
    for i, b in enumerate(built):
        af.append(f'[{i}:a]aresample=48000,aformat=channel_layouts=stereo,'
                  f'apad=whole_dur={b["dur"]:.3f},atrim=0:{b["dur"]:.3f},asetpts=PTS-STARTPTS[v{i}]')
    af.append(''.join(f'[v{i}]' for i in range(len(built))) +
              f'concat=n={len(built)}:v=0:a=1[voice]')
    af.append(f'[{len(built)}:a]aresample=48000,volume=0.26[bedraw]')
    af.append('[bedraw][voice]sidechaincompress=threshold=0.028:ratio=9:attack=12:release=380[duck]')
    sfx_all = list(sfx_plan)
    clock = 0.0
    for b in built[1:]:
        sfx_all.append({'kind': 'whoosh', 'at': round(clock, 3), 'volume': 0.3, 'lead': 0.0})
        clock += b['dur']
    for c in callouts:
        sfx_all.append({'kind': 'impact', 'at': c['at'], 'volume': 0.45, 'lead': 0.0})
    sfx_all.sort(key=lambda e: e['at'])
    labels_in = ['[voice]', '[duck]']
    for k, e in enumerate(sfx_all):
        acmd += ['-i', str(AUDIO / SFX_FILES[e['kind']])]
        ms = int(round(e['at'] * 1000))
        ln_ = RS.SFX_LEN.get(e['kind']) or RS.dur_of(AUDIO / SFX_FILES[e['kind']])
        RS.SFX_LEN[e['kind']] = ln_
        trim = ''
        if e['kind'] == 'riser' and e.get('lead', 0) > 0.5:
            trim = f'atrim=0:{e["lead"]:.3f},asetpts=PTS-STARTPTS,afade=t=out:st={e["lead"] - 0.3:.3f}:d=0.3,'
        af.append(f"[{k + len(built) + 1}:a]aresample=48000,aformat=channel_layouts=stereo,"
                  f"volume={e['volume']},{trim}adelay={ms}|{ms},apad[s{k}]")
        labels_in.append(f'[s{k}]')
    af.append(f"{''.join(labels_in)}amix=inputs={len(labels_in)}:duration=first:"
              f"dropout_transition=0:normalize=0[mix]")
    mix = tmp / 'mix.wav'
    run(acmd + ['-filter_complex', ';'.join(af), '-map', '[mix]', '-t', f'{total:.3f}',
                '-c:a', 'pcm_s16le', str(mix)])
    r = run([FF, '-hide_banner', '-nostats', '-i', str(mix), '-af',
             'loudnorm=I=-14:TP=-1.5:LRA=11:print_format=json', '-f', 'null', '-'])
    st = json.loads(r.stderr[r.stderr.rfind('{'):r.stderr.rfind('}') + 1])
    ln = ('loudnorm=I=-14:TP=-1.5:LRA=11:measured_I={input_i}:measured_TP={input_tp}:'
          'measured_LRA={input_lra}:measured_thresh={input_thresh}:offset={target_offset}:'
          'linear=true').format(**st)

    composed = tmp / 'composed.ass'
    if callouts:
        RS.compose_captions(base_ass, cues, [], composed)          # keyword emphasis + styles
        extra = [f"Dialogue: 1,{RS._fmt_ts(c['at'])},{RS._fmt_ts(c['at'] + c['dur'])},Call,,0,0,0,,"
                 f"{{\\an5\\pos(960,760)\\fscx135\\fscy135\\fad(60,180)\\t(0,160,\\fscx100\\fscy100)}}"
                 f"{c['text']}" for c in callouts]
        txt = composed.read_text(encoding='utf-8').rstrip('\n') + '\n' + '\n'.join(extra) + '\n'
        composed.write_text(txt, encoding='utf-8')
    else:
        composed = base_ass

    out = outdir / f'{key}-FINAL-1080p.mp4'
    vf = (f"drawbox=x=0:y=1072:w='iw*min(1,t/{total})':h=8:color={GOLD}@0.85:t=fill,"
          f"ass={composed}:fontsdir={FONTS_DIR}")
    run([FF, '-v', 'error', '-y', '-i', str(plate), '-i', str(mix), '-vf', vf, '-af', ln,
         '-c:v', 'libx264', '-preset', 'veryfast', '-crf', '21', '-pix_fmt', 'yuv420p',
         '-r', str(FPS), '-c:a', 'aac', '-b:a', '192k', '-ar', '48000',
         '-movflags', '+faststart', str(out)])
    chk = subprocess.run([FF, '-v', 'error', '-xerror', '-i', str(out), '-f', 'null', '-'],
                         capture_output=True, timeout=3600)
    if chk.returncode:
        raise RuntimeError('the long render failed full decode')
    for stale in (plate, mix):
        stale.unlink(missing_ok=True)

    sheet = []
    for k, t in enumerate(RS.np_arange(2.0, total, max(8.0, total / 18))):
        f = qc / f'{key}-f{k:02d}.jpg'
        RS.grab_frame(out, t, f, width=384)
        sheet.append((f, t))
    RS.contact_sheet(sheet, qc / f'{key}-sheet.jpg', cols=6)
    for f, _ in sheet:
        f.unlink()
    for b in built:
        Path(b['path']).unlink(missing_ok=True)
    print(f'  {key} {total:.1f}s, {len(built)} scenes, {sum(len(b["shots"]) for b in built)} shots '
          f'(longest still {max(b["max_still_s"] for b in built):.2f}s), captions {cap_source}, '
          f'{len(callouts)} callouts, {len(sfx_all)} sfx -> {out.name} {out.stat().st_size} bytes',
          flush=True)
    return {'key': key, 'output': str(out.relative_to(ROOT)) if out.is_relative_to(ROOT) else str(out),
            'duration_s': round(total, 2),
            'captions': cap_source, 'mood': mood, 'max_still_s': max(b['max_still_s'] for b in built),
            'missing_slots': sorted({m for b in built for m in b['missing']}),
            'scenes': [{k: v for k, v in b.items() if k != 'path'} for b in built],
            'callouts': callouts, 'sfx': sfx_all, 'words': sum(len(t.split()) for t in texts[:len(scenes)])}


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.split('\n\n')[0])
    ap.add_argument('--episode', required=True)
    ap.add_argument('--render', action='store_true', help='render (default unless --align)')
    args = ap.parse_args()
    episode = Path(args.episode) if Path(args.episode).is_absolute() else ROOT / args.episode
    try:
        plan = load_scenes(episode)
        slots = RS.manifest_slots(episode)
        result = build_long(episode, plan, slots)
    except BaseException:
        diag = episode / 'final' / 'diagnostic.txt'
        diag.parent.mkdir(parents=True, exist_ok=True)
        diag.write_text(traceback.format_exc(), encoding='utf-8')
        raise
    rp = episode / 'final' / 'render-report-long.json'
    rp.write_text(json.dumps({'episode': episode.name, 'long': result}, indent=1), encoding='utf-8')
    return 0


if __name__ == '__main__':
    sys.exit(main())
