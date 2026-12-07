"""Render standalone vertical Shorts for an episode directory (fast-cut, captioned, mixed).

The Katran-style unit of production is the Short itself: a dedicated 30-60 s script, its
own narration clip, its own shot list of licensed B-roll, burned-in word-timed captions,
kinetic number callouts, cut-synced sound effects and a mix at -14 LUFS. This renderer is
episode-agnostic; everything it needs comes from the episode directory:

    production/<episode>/shorts.json     the plan (see below)
    production/<episode>/script.md       [NARRATOR] blocks; `scene` picks one
    production/<episode>/voice/*.mp3     the narration
    production/<episode>/broll/          normalised clips + manifest.json (fetch_broll.py)
    production/<episode>/captions/       <key>-ALIGNED.ass/.json (this file, --align)
                                         or <key>-ESTIMATED.ass as the fallback

Plan shape (durations are seconds before fitting to the narration):

    {"shorts": [{
      "key": "short-01", "voice": "voice/short-01.mp3", "title": "2-4 WORDS", "scene": 0,
      "shots": [
        {"slot": "dsn-dish", "dur": 2.6, "move": "push", "x": "cut", "label": "ARTIST CONCEPT"},
        {"slot": "team-video", "dur": 3.0, "start": 12.0, "speed": 1.1, "focus": "top", "x": "fade"},
        {"explainer": "lightday", "dur": 6.5, "x": "wipeleft"}
      ],
      "callouts": [{"text": "25.9 BILLION KM", "sub": "ek light-day", "at_text": "25.9 billion"}],
      "sfx": [{"kind": "riser", "at_text": "14 November", "lead": 2.0}]
    }]}

Rules that are enforced, not optional:
  * no still image may stay on screen longer than MAX_STILL (3.0 s); explainers and video
    shots are moving pictures and may run longer;
  * a slot that did not resolve to licensed footage becomes a clearly labelled ORIGINAL
    GRAPHIC plate, never an unverified substitute;
  * the aligned caption file is used only when its recorded hash matches the script text
    and the voice file as they are now, otherwise the character-weight estimate is used;
  * a callout/sfx `at_text` must occur in the narration, otherwise the render stops.
"""
from __future__ import annotations

import argparse
import datetime as dt
import json
import os
import re
import subprocess
import sys
import traceback
from pathlib import Path

import imageio_ffmpeg

sys.path.insert(0, str(Path(__file__).resolve().parent))
import align_captions as AC  # noqa: E402

FF = imageio_ffmpeg.get_ffmpeg_exe()
ROOT = Path(__file__).resolve().parent.parent
# Original music and effects, synthesised by scripts/make_audio.py (zero budget, no
# third-party audio). The directory is generated, not committed: run the script first.
AUDIO = ROOT / 'audio'
FONTS_DIR = ROOT / 'production' / '01-m87-black-hole' / 'fonts'
DEJAVU = '/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf'
FONT = DEJAVU if Path(DEJAVU).exists() else str(FONTS_DIR / 'NotoSansDevanagari-Bold.ttf')
W, H, FPS = 1080, 1920, 24
MAX_STILL = 3.0
GOLD, SKY = '0xF2B84B', '0xABD9EA'
MOVES = ('push', 'pull', 'panl', 'panr', 'tiltup', 'tiltdown', 'punch', 'drift')
TRANSITIONS = ('cut', 'fade', 'wipeleft', 'wiperight', 'wipeup', 'slideup', 'slidedown',
               'zoomin', 'circleopen', 'radial', 'hblur', 'pixelize', 'smoothup', 'smoothleft')
EXPLAINERS = ('lightday', 'silence', 'fivemonths', 'roundtrip')
SFX_FILES = {'whoosh': 'whoosh.wav', 'whoosh-up': 'whoosh-up.wav', 'impact': 'impact.wav',
             'riser': 'riser.wav', 'ding': 'ding.wav', 'swell': 'swell.wav', 'tick': 'tick.wav'}
BED_MOODS = ('mystery', 'tense', 'hope', 'dark', 'upbeat')

# The effect that matches the motion of each transition: a dissolve grows (swell), a lateral
# move carries air (whoosh), an opening or a zoom pulls the other way (whoosh-up), a pixel
# effect clicks. A hard cut gets nothing - see the sound-design note in build_short().
TRANSITION_SFX = {'fade': 'swell', 'wipeleft': 'whoosh', 'wiperight': 'whoosh', 'wipeup': 'whoosh',
                  'slideup': 'whoosh', 'slidedown': 'whoosh', 'smoothup': 'whoosh',
                  'smoothleft': 'whoosh', 'hblur': 'whoosh', 'zoomin': 'whoosh-up',
                  'circleopen': 'whoosh-up', 'radial': 'whoosh-up', 'pixelize': 'tick'}
NAVY, GOLD_RGB, WHITE_RGB, SKY_RGB, RED_RGB = (8, 13, 28), (242, 184, 75), (250, 250, 252), (171, 217, 234), (214, 69, 48)


SFX_LEN: dict = {}


def run(cmd, timeout=3600):
    r = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout)
    if r.returncode:
        raise RuntimeError(f'ffmpeg failed ({r.returncode}):\n{r.stderr[-1500:]}')
    return r


def dur_of(path: Path) -> float:
    return AC.audio_duration(path, FF)


# ------------------------------------------------------------------ plan and text
def load_plan(episode: Path) -> list[dict]:
    plan = json.loads((episode / 'shorts.json').read_text(encoding='utf-8'))
    specs = plan.get('shorts') or []
    if not specs:
        raise RuntimeError('shorts.json has no shorts')
    keys = [s['key'] for s in specs]
    if len(set(keys)) != len(keys):
        raise RuntimeError('duplicate short keys in shorts.json')
    for spec in specs:
        if spec.get('mood', 'mystery') not in BED_MOODS:
            raise RuntimeError(f"unknown mood {spec.get('mood')!r}; choose from {', '.join(BED_MOODS)}")
        for shot in spec.get('shots') or []:
            if 'explainer' in shot:
                if shot['explainer'] not in EXPLAINERS:
                    raise RuntimeError(f"unknown explainer {shot['explainer']!r}")
            elif 'slot' not in shot:
                raise RuntimeError(f"shot needs a slot or an explainer: {shot}")
            if shot.get('move') and shot.get('move') not in MOVES:
                raise RuntimeError(f"unknown move {shot['move']!r}")
            if shot.get('x') and shot['x'] not in TRANSITIONS:
                raise RuntimeError(f"unknown transition {shot['x']!r}")
    return specs


def narration_text(episode: Path, spec: dict) -> str:
    blocks = AC.narration_texts(episode / 'script.md')
    idx = int(spec.get('scene', 0))
    if not blocks or idx >= len(blocks):
        raise RuntimeError(f'script.md has no [NARRATOR] block #{idx}')
    return blocks[idx]


def fit_durations(shots: list[dict], total: float) -> list[float]:
    """Scale the planned durations to the narration; refuse any still longer than MAX_STILL."""
    planned = [float(s.get('dur', 2.5)) for s in shots]
    overlaps = sum(xfadeDur(s) for s in shots[1:])
    # timeline length = sum(durations) - sum(transition overlaps), so sum(durations) = total + overlaps
    k = (total + overlaps) / sum(planned)
    durs = [d * k for d in planned]
    for s, d in zip(shots, durs):
        if 'slot' in s and d > MAX_STILL + 1e-6:
            raise RuntimeError(
                f"shot {s['slot']!r} would run {d:.2f}s; a still may not exceed {MAX_STILL}s. "
                f'Add shots (narration is {total:.1f}s, {len(shots)} shots).')
    # k already makes sum(durs) - overlaps == total; this only mops up float noise.
    if sum(durs) - overlaps < total - 0.05:
        durs[-1] += total - (sum(durs) - overlaps)
    return durs


def frame_plan(shots: list[dict], durs: list[float], total: float) -> tuple[list[int], list[int]]:
    """Exact frame counts per shot and per transition, so the picture is exactly `total`.

    Every transition consumes its cross-fade frames plus one frame of slack (xfade
    truncates the whole chain when the offset overshoots the accumulated input, ffmpeg 9),
    so the frames the shots must supply are `total` plus all of that. The total is spread
    over the shots in proportion to their planned durations and the rounding residual is
    dealt out one frame at a time, so no single shot is stretched: the 3-second rule is
    re-checked here on the final frame counts, because that is what actually gets rendered.
    """
    xf = [max(1, int(round(xfadeDur(sh) * FPS))) for sh in shots]
    xf[0] = 0
    target = int(round(total * FPS))
    need = target + sum(xf) + (len(shots) - 1)
    scale = need / sum(durs)
    n = [max(2, int(round(d * scale))) for d in durs]
    resid = need - sum(n)
    order = sorted(range(len(n)), key=lambda i: -n[i])
    j = 0
    while resid != 0:
        if j > 8 * len(order):
            raise RuntimeError(f'frame plan does not converge (residual {resid})')
        idx = order[j % len(order)]
        step = 1 if resid > 0 else -1
        # never push a still past the 3-second rule to absorb rounding; another shot takes it
        at_limit = step > 0 and 'slot' in shots[idx] and (n[idx] + 1) / FPS > MAX_STILL + 1e-6
        if n[idx] + step >= 2 and not at_limit:
            n[idx] += step
            resid -= step
        j += 1
    for sh, k in zip(shots, n):
        if 'slot' in sh and k / FPS > MAX_STILL + 1e-6:
            raise RuntimeError(
                f"shot {sh['slot']!r} would run {k / FPS:.2f}s; a still may not exceed "
                f'{MAX_STILL}s. Add shots (narration is {total:.1f}s, {len(shots)} shots).')
    return n, xf


def xfadeDur(shot: dict) -> float:
    x = shot.get('x', 'cut')
    if x == 'cut':
        return 0.04
    return float(shot.get('xdur', 0.3))


def manifest_slots(episode: Path) -> dict:
    mf = episode / 'broll' / 'manifest.json'
    if not mf.exists():
        return {}
    return {s['slot']: s for s in json.loads(mf.read_text(encoding='utf-8'))['slots']}


def make_plate(name: str, tmp: Path) -> Path:
    """Labelled original plate used when licensed footage for a slot is unavailable."""
    from PIL import Image, ImageDraw, ImageFont
    tmp.mkdir(parents=True, exist_ok=True)
    p = tmp / f'plate-{name}.png'
    if p.exists():
        return p
    img = Image.new('RGB', (W, H), NAVY)
    d = ImageDraw.Draw(img)
    for y in range(H):
        v = int(10 + 22 * y / H)
        d.line([(0, y), (W, y)], fill=(v, v + 8, v + 30))
    try:
        f, f2 = ImageFont.truetype(FONT, 44), ImageFont.truetype(FONT, 24)
    except OSError:
        f = f2 = ImageFont.load_default()
    for text, fnt, fill, dy in (('ORIGINAL GRAPHIC PLATE', f, GOLD_RGB, -60),
                                ('no licensed footage resolved', f2, SKY_RGB, 10),
                                (f'for slot: {name}', f2, SKY_RGB, 44)):
        box = d.textbbox((0, 0), text, font=fnt)
        d.text(((W - (box[2] - box[0])) / 2, H / 2 + dy), text, font=fnt, fill=fill)
    img.save(p)
    return p


def resolve_shot(shot: dict, slots: dict, tmp: Path):
    """Return (path, is_still, credit, label, nasa_id). Unresolved slots become labelled plates."""
    entry = slots.get(shot.get('slot', ''))
    path, nasa_id = None, ''
    if entry and entry.get('status') == 'ok':
        path = entry.get('local_vertical') or entry.get('local_landscape')
        if path and not Path(path).exists():
            path = None
        nasa_id = entry.get('nasa_id', '')
    label = str(shot.get('label') or '')
    if not path:
        return make_plate(shot.get('slot', 'blank'), tmp), True, 'ORIGINAL GRAPHIC', '', ''
    return Path(path), entry.get('kind') == 'image', entry.get('credit') or 'NASA', label, nasa_id


# ------------------------------------------------------------------ captions
def estimated_cues(text: str, total: float) -> list:
    sents = AC.split_sentences(text)
    weights = [max(6, len(s)) for s in sents]
    wsum, t, out = sum(weights) or 1, 0.15, []
    span = max(0.5, total - 0.3)
    for s, w in zip(sents, weights):
        cd = span * w / wsum
        out.append([t, min(t + cd - 0.05, total), s])
        t += cd
    return out


def _parse_ts(x: str) -> float:
    h, m, s = x.split(':')
    return int(h) * 3600 + int(m) * 60 + float(s)


def _fmt_ts(x: float) -> str:
    x = max(0.0, float(x))
    return f'{int(x // 3600)}:{int((x % 3600) // 60):02d}:{x % 60:05.2f}'


def aligned_cues(episode: Path, key: str, text: str, voice_dur: float):
    """Word-timed cues only if the recorded hash matches this text and voice; else None."""
    ass = episode / 'captions' / f'{key}-ALIGNED.ass'
    rep = episode / 'captions' / f'{key}-ALIGNED.json'
    if not (ass.exists() and rep.exists()):
        return None
    report = json.loads(rep.read_text(encoding='utf-8'))
    if not report.get('ok') or report.get('episode_hash') != AC.episode_hash([text], [voice_dur]):
        return None
    cues = []
    for line in ass.read_text(encoding='utf-8').splitlines():
        if line.startswith('Dialogue:'):
            f = line.split(',', 9)
            cues.append([_parse_ts(f[1]), _parse_ts(f[2]), f[9]])
    return cues or None


DEV_DIGITS = str.maketrans('०१२३४५६७८९', '0123456789')
PHRASE_METHODS: list[dict] = []


def _norm(x: str) -> str:
    """Lower-case, Devanagari digits to ASCII, every punctuation mark to a space."""
    x = x.lower().translate(DEV_DIGITS)
    x = re.sub(r'[^0-9a-z\u0900-\u097f]+', ' ', x)
    return ' '.join(x.split())


def _remember(phrase: str, at: float, how: str) -> float:
    PHRASE_METHODS.append({'phrase': phrase, 'at': round(float(at), 3), 'how': how})
    return float(at)


def time_of_phrase(cues: list, phrase: str, text: str | None = None,
                   total: float | None = None) -> float:
    """Start time of the narration phrase `phrase`.

    The aligned captions come from a speech model that may spell the Hinglish narration
    differently from the script (Devanagari script, other word breaks, "billions"), so the
    match is layered and, when the script text is available, never fatal:
      1 normalised substring in a cue
      2 every token of the phrase present in one cue
      3 the phrase's word position in the script, mapped onto the cue timeline
      4 the estimate derived from that same script
    Without `text` an absent phrase still raises, which keeps callers that have no fallback
    fail-closed.
    """
    needle = _norm(phrase)
    for a, _, t in cues:
        if needle and needle in _norm(t):
            return _remember(phrase, a, 'aligned-exact')
    toks = [x for x in needle.split() if x]
    if toks:
        for a, _, t in cues:
            have = set(_norm(t).split())
            if all(x in have for x in toks):
                return _remember(phrase, a, 'aligned-tokens')
    if text is not None and cues:
        pos = _norm(text).find(needle)
        if pos >= 0:
            wi = _norm(text)[:pos].count(' ')
            acc = 0
            for a, b, t in cues:
                k = max(1, len(_norm(t).split()))
                if wi < acc + k:
                    return _remember(phrase, a + (b - a) * (wi - acc) / k, 'script-word-index')
                acc += k
    if text is not None and total:
        for a, _, t in estimated_cues(text, total):
            if needle and needle in _norm(t):
                return _remember(phrase, a, 'script-estimate')
    raise RuntimeError(f'{phrase!r} does not occur in the narration captions or the script')


def emphasise_keyword(line: str) -> str:
    """Gold on exactly one keyword per caption: a number if the line has one, else the
    longest word. Emphasising everything emphasises nothing (playbook section 3)."""
    if not line.startswith('Dialogue:') or ',Cap,' not in line:
        return line
    parts = line.split(',', 9)
    if len(parts) < 10 or '\\pos' in parts[9]:
        return line
    words = parts[9].split(' ')
    idx = next((i for i, w in enumerate(words) if any(c.isdigit() for c in w)), None)
    if idx is None:
        idx = max(range(len(words)), key=lambda i: len(words[i]))
        if len(words[idx].strip('.,!?')) < 6:
            return line
    words[idx] = '{\\c&H004BB4F2&}' + words[idx] + '{\\c&H00FFFFFF&}'
    parts[9] = ' '.join(words)
    return ','.join(parts[:9]) + ',' + parts[9]


def compose_captions(cues_ass: Path, cues: list, callouts: list, out: Path,
                     script: str | None = None, total: float | None = None) -> list[dict]:
    """Captions plus kinetic callouts (an ASS event each, popped in and faded out).

    `script` is the narration text the cues were timed against; it is the fallback the
    callout phrases are looked up in when the captions spell them differently. (The local
    `text` below is the ASS file, hence the different name.)"""
    text = cues_ass.read_text(encoding='utf-8')
    style = ('Style: Call,DejaVu Sans,96,&H00FFFFFF,&H00FFFFFF,&H001C0D08,&H78000000,'
             '-1,0,0,0,100,100,0,0,1,9,3,5,40,40,0,1')
    sub_style = ('Style: Sub,DejaVu Sans,46,&H004BB4F2,&H004BB4F2,&H001C0D08,&H00000000,'
                 '-1,0,0,0,100,100,0,0,1,5,2,5,40,40,0,1')
    text = '\n'.join(emphasise_keyword(ln) for ln in text.split('\n'))
    text = text.replace('\n[Events]', f'\n{style}\n{sub_style}\n\n[Events]', 1)
    lines = []
    placed = []
    for c in callouts:
        at = float(c['at']) if 'at' in c else time_of_phrase(cues, c['at_text'], script, total)
        dur = float(c.get('dur', 2.2))
        y = int(c.get('y', 1120))
        main = str(c['text']).replace('{', '(').replace('}', ')')
        sub = str(c.get('sub', '')).replace('{', '(').replace('}', ')')
        # pop in (135% -> 100% in 160 ms), hold, fade out; thick dark outline for legibility
        ev = (f"Dialogue: 1,{_fmt_ts(at)},{_fmt_ts(at + dur)},Call,,0,0,0,,"
              f"{{\\an5\\pos(540,{y})\\fscx135\\fscy135\\fad(60,180)"
              f"\\t(0,160,\\fscx100\\fscy100)}}{main}")
        lines.append(ev)
        if sub:
            lines.append(f"Dialogue: 1,{_fmt_ts(at + 0.15)},{_fmt_ts(at + dur)},Sub,,0,0,0,,"
                         f"{{\\an5\\pos(540,{y + 92})\\fad(120,160)}}{sub}")
        placed.append({'text': main, 'at': round(at, 2), 'dur': dur})
    if lines:
        text = text.rstrip('\n') + '\n' + '\n'.join(lines) + '\n'
    out.write_text(text, encoding='utf-8')
    return placed


def align(episode: Path, spec: dict, text: str, model: str, languages=('en', 'hi')) -> dict:
    """Word-time the Short's own voice track; writes <key>-ALIGNED.ass and .json."""
    voice = episode / spec['voice']
    vd = dur_of(voice)
    best = None
    for lang in languages:
        res = AC.align_audio(voice, text, vd, AC.load_transcriber(model, lang), AC.MIN_COVERAGE)
        best = dict(res, language=lang) if best is None or res['coverage'] > best['coverage'] else best
        if res['ok']:
            break
    h = AC.episode_hash([text], [vd])
    capdir = episode / 'captions'
    capdir.mkdir(parents=True, exist_ok=True)
    report = {'key': spec['key'], 'episode': episode.name,
              'generated_at': dt.datetime.now(dt.timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ'),
              'model': model, 'languages': list(languages), 'min_coverage': AC.MIN_COVERAGE,
              'episode_hash': h, 'ok': bool(best['ok']), 'coverage': round(best['coverage'], 3),
              'anchors': best['anchors'], 'tokens': best['tokens'], 'language': best['language'],
              'voice_dur': round(vd, 3)}
    if best['ok']:
        cues, kept, mode = AC.retime(best['cues'], vd)
        if mode == 'estimated':
            report.update(ok=False, mode='estimated', note='no plausible leading cue; estimate used')
        else:
            report.update(mode=mode, cues=len(cues), cues_aligned=kept)
            AC.write_ass(cues, capdir / f"{spec['key']}-ALIGNED.ass", 'short')
    else:
        report.update(mode='estimated', note=f"coverage {best['coverage']:.0%} below minimum")
    (capdir / f"{spec['key']}-ALIGNED.json").write_text(json.dumps(report, indent=1), encoding='utf-8')
    print(f"  {spec['key']} captions: {report['mode']}, coverage {best['coverage']:.0%} "
          f"({best['anchors']}/{best['tokens']} tokens, {best['language']})", flush=True)
    return report


# ------------------------------------------------------------------ shots
def build_still(tag: str, shot: dict, n: int, src: Path, tmp: Path) -> Path:
    out = tmp / f'shot-{tag}.mp4'
    n = max(2, int(n))
    move = shot.get('move', 'push')
    f = f'on/{n}'
    if move == 'push':
        z, x, y = f'1.10+0.30*{f}', 'iw/2-(iw/zoom/2)', 'ih/2-(ih/zoom/2)'
    elif move == 'pull':
        z, x, y = f'1.40-0.30*{f}', 'iw/2-(iw/zoom/2)', 'ih/2-(ih/zoom/2)'
    elif move in ('panl', 'panr'):
        z, y = '1.32', 'ih/2-(ih/zoom/2)'
        x = f'(iw-iw/zoom)*(1-{f})' if move == 'panl' else f'(iw-iw/zoom)*({f})'
    elif move in ('tiltup', 'tiltdown'):
        z = '1.32'
        x = 'iw/2-(iw/zoom/2)'
        y = f'(ih-ih/zoom)*(1-{f})' if move == 'tiltup' else f'(ih-ih/zoom)*({f})'
    elif move == 'punch':      # fast push in the first 0.35 s, then a slow drift
        z, x, y = f'1.0+0.28*min(1,{f}*{n}/8)+0.06*{f}', 'iw/2-(iw/zoom/2)', 'ih/2-(ih/zoom/2)'
    else:                      # drift: slow diagonal
        z, x, y = f'1.22+0.08*{f}', f'(iw-iw/zoom)*0.5+30*sin({f}*3)', f'(ih-ih/zoom)*0.5+40*{f}'
    vf = (f"scale={W * 2}:{H * 2}:force_original_aspect_ratio=increase,crop={W * 2}:{H * 2},"
          f"zoompan=z='{z}':x='{x}':y='{y}':d={n}:s={W}x{H}:fps={FPS},"
          f"eq=contrast=1.06:saturation=1.08:brightness=-0.02,setsar=1,format=yuv420p")
    run([FF, '-v', 'error', '-y', '-i', str(src), '-vf', vf, '-frames:v', str(n), '-an',
         '-c:v', 'libx264', '-preset', 'veryfast', '-crf', '20', '-pix_fmt', 'yuv420p', str(out)])
    return out


def build_video(tag: str, shot: dict, n: int, src: Path, tmp: Path) -> Path:
    out = tmp / f'shot-{tag}.mp4'
    n = max(2, int(n))
    dur = n / FPS
    ph = float(shot.get('phase', 2.0))
    speed = float(shot.get('speed', 1.0))
    bw, bh = int(W * 1.14), int(H * 1.14)
    focus = shot.get('focus', 'center')
    fx, fy = {'center': (f'(iw-{W})/2', f'(ih-{H})/2'), 'top': (f'(iw-{W})/2', '0'),
              'upper': (f'(iw-{W})/2', f'(ih-{H})*0.18'), 'left': ('0', f'(ih-{H})/2'),
              'right': (f'(iw-{W})', f'(ih-{H})/2'), 'bottom': (f'(iw-{W})/2', f'(ih-{H})')}.get(
                  focus, (f'(iw-{W})/2', f'(ih-{H})/2'))
    vf = (f"scale={bw}:{bh}:force_original_aspect_ratio=increase,crop={bw}:{bh},"
          f"crop={W}:{H}:x='{fx}+{int(W * 0.02)}*sin(t/5+{ph})':y='{fy}+{int(H * 0.012)}*cos(t/6+{ph})',"
          f"eq=contrast=1.06:saturation=1.08:brightness=-0.02,fps={FPS},setsar=1,format=yuv420p")
    start = float(shot.get('start', 0.0))
    cmd = [FF, '-v', 'error', '-y', '-stream_loop', '-1']
    if start:
        cmd += ['-ss', f'{start:.3f}']
    cmd += ['-t', f'{dur * speed + 0.2:.3f}', '-i', str(src)]
    if speed != 1.0:
        vf = f'setpts=PTS/{speed},{vf}'
    cmd += ['-vf', vf, '-an', '-t', f'{dur + 0.2:.3f}', '-frames:v', str(n), '-c:v', 'libx264',
            '-preset', 'veryfast', '-crf', '20', '-pix_fmt', 'yuv420p', '-r', str(FPS), str(out)]
    run(cmd)
    return out


# ------------------------------------------------------------------ automatic shot list
# A Short without an explicit `shots` list is edited from its `pool` with these rotating
# patterns, so a hundred videos do not need a hundred hand-written shot lists, and no two
# generated edits repeat the same rhythm. Hard cuts dominate (fast cutting holds attention);
# a moving transition lands about every fourth shot so the effects have somewhere to be.
SHORT_SHOT_PATTERN = [2.6, 2.5, 2.2, 2.4, 2.0, 2.5, 2.4, 2.6, 1.8, 2.4]   # all <= 2.6 s
SHORT_MOVE_PATTERN = ['push', 'punch', 'panl', 'pull', 'panr', 'tiltup', 'drift', 'tiltdown']
SHORT_X_PATTERN = ['cut', 'cut', 'wipeleft', 'cut', 'fade', 'cut', 'cut', 'slideup',
                   'cut', 'zoomin']


def auto_shots_short(spec: dict, total: float, slots: dict) -> list[dict]:
    """Fill a Short's narration length with varied shots from its pool (see SHORT_* patterns)."""
    pool = [p for p in (spec.get('pool') or []) if slots.get(p, {}).get('status') == 'ok']
    if not pool:
        raise RuntimeError(f"{spec['key']} has no shots and no resolved pool to edit with")
    count = max(6, int(round(total / (sum(SHORT_SHOT_PATTERN) / len(SHORT_SHOT_PATTERN)))))
    count = max(count, int(-(-total // 2.2)))      # transitions stretch the list; plan for 2.2 s
    shots = []
    for i in range(count):
        slot = pool[i % len(pool)]
        shot = {'slot': slot, 'dur': SHORT_SHOT_PATTERN[i % len(SHORT_SHOT_PATTERN)],
                'move': SHORT_MOVE_PATTERN[i % len(SHORT_MOVE_PATTERN)],
                'x': SHORT_X_PATTERN[i % len(SHORT_X_PATTERN)]}
        if slots[slot].get('kind') == 'video':
            shot.pop('move')
            shot.update(start=float((i * 7) % 40), speed=1.0,
                        focus=['center', 'upper', 'left', 'right', 'top'][i % 5], phase=i % 5 * 0.7)
        shots.append(shot)
    shots[0]['x'] = 'cut'
    return shots


# ------------------------------------------------------------------ original explainers
def _font(size: int):
    from PIL import ImageFont
    try:
        return ImageFont.truetype(FONT, size)
    except OSError:
        return ImageFont.load_default()


def _centre(d, xy, text, fnt, fill):
    box = d.textbbox((0, 0), text, font=fnt)
    d.text((xy[0] - (box[2] - box[0]) / 2, xy[1] - (box[3] - box[1]) / 2), text, font=fnt, fill=fill)


def _bg(d):
    for y in range(H):
        v = int(8 + 16 * y / H)
        d.line([(0, y), (W, y)], fill=(v, v + 6, v + 26))


def _stars(d, seed=7):
    import random
    rnd = random.Random(seed)
    for _ in range(140):
        x, y, r = rnd.randrange(W), rnd.randrange(H), rnd.choice((1, 1, 1, 2))
        c = rnd.randrange(120, 230)
        d.ellipse([x, y, x + r, y + r], fill=(c, c, min(255, c + 20)))


def _tag(d, text='ORIGINAL ANIMATION - schematic, not to scale'):
    _centre(d, (W / 2, H - 150), text, _font(30), GOLD_RGB)


def _probe(d, x, y, s=1.0):
    """Schematic Voyager: dish, body, boom, magnetometer strut - all drawn, no image."""
    d.ellipse([x - 95 * s, y - 42 * s, x + 95 * s, y + 42 * s], outline=(205, 210, 220), width=max(2, int(10 * s)))
    d.rectangle([x - 16 * s, y + 34 * s, x + 16 * s, y + 150 * s], fill=(190, 195, 205))
    d.line([(x - 130 * s, y + 150 * s), (x + 130 * s, y + 150 * s)], fill=GOLD_RGB, width=max(2, int(8 * s)))
    d.line([(x, y + 150 * s), (x - 150 * s, y + 260 * s)], fill=(190, 195, 205), width=max(2, int(6 * s)))


def _earth(d, x, y, r):
    for rr, c in ((r * 1.18, (18, 50, 110)), (r, (30, 90, 170)), (r * 0.82, (70, 150, 225))):
        d.ellipse([x - rr, y - rr, x + rr, y + rr], fill=c)
    d.ellipse([x - r * 0.5, y - r * 0.3, x + r * 0.1, y + r * 0.25], fill=(60, 140, 90))


def explainer_lightday(n: int, tmp: Path) -> Path:
    """Three phases: the signal leaves Earth (close), the gulf (wide, counter runs), arrival."""
    from PIL import Image, ImageDraw
    frames = tmp / 'lightday'
    frames.mkdir(parents=True, exist_ok=True)
    n = max(2, int(n))
    for i in range(n):
        t = i / max(1, n - 1)
        img = Image.new('RGB', (W, H), NAVY)
        d = ImageDraw.Draw(img)
        _bg(d)
        _stars(d)
        # world coordinates: Earth (540, 1500) r=150; Voyager (540, 560). Camera: scale + pan.
        cam = 1.0
        ox, oy = 0.0, 0.0
        if t < 0.3:                 # close on Earth, pulling back
            u = t / 0.3
            cam = 2.1 - 1.1 * u
            ox, oy = 0.0, (1 - u) * -420
        elif t > 0.82:              # push in on Voyager for the arrival
            u = (t - 0.82) / 0.18
            cam = 1.0 + 0.9 * u
            ox, oy = 0.0, u * 560
        def P(x, y):
            return (W / 2 + (x - W / 2) * cam, H / 2 + (y - H / 2) * cam + oy)
        ex, ey = P(540, 1500)
        _earth(d, ex, ey, 150 * cam)
        vx, vy = P(540, 560)
        if t <= 0.84:
            _probe(d, vx, vy, cam)
        d.line([P(540, 1350), P(540, 720)], fill=(50, 70, 110), width=max(2, int(4 * cam)))
        prog = min(1.0, max(0.0, (t - 0.1) / 0.74))
        sy = 1350 + (720 - 1350) * prog
        sx, syy = P(540, sy)
        for r, w in ((int(46 * cam), 3), (int(30 * cam), 3), (int(16 * cam), 0)):
            if w:
                d.ellipse([sx - r, syy - r, sx + r, syy + r], outline=GOLD_RGB, width=w)
        d.ellipse([sx - int(14 * cam), syy - int(14 * cam), sx + int(14 * cam), syy + int(14 * cam)], fill=(255, 224, 140))
        if t >= 0.84:
            for k in range(3):
                rr = (t - 0.84) / 0.16 * 300 + k * 70
                d.ellipse([vx - rr, vy - rr, vx + rr, vy + rr], outline=(255, 224, 140), width=3)
        hours = int(round(24 * prog))
        _centre(d, (W / 2, 230), f'{hours} GHANTE', _font(140), WHITE_RGB)
        _centre(d, (W / 2, 345), 'radio signal ka safar: Earth se Voyager 1 tak', _font(36), (200, 205, 215))
        if t < 0.3:
            _centre(d, (W / 2, H - 300), 'EARTH', _font(54), SKY_RGB)
        else:
            _centre(d, P(540, 1640), 'EARTH', _font(int(max(28, 54 * cam))), SKY_RGB)
            if t < 0.82:
                _centre(d, P(540, 500), 'VOYAGER 1', _font(int(max(28, 54 * cam))), SKY_RGB)
        if t >= 0.84:
            _centre(d, (W / 2, 1040), 'SIGNAL PAHUNCHA', _font(64), GOLD_RGB)
        _tag(d)
        img.save(frames / f'{i:04d}.png')
    return _frames_to_mp4(frames, tmp / 'explainer-lightday.mp4', n)


def explainer_silence(n: int, tmp: Path) -> Path:
    """Data bars stream from the probe, then stop: a flat carrier line, 'SIRF CARRIER TONE'."""
    from PIL import Image, ImageDraw
    import random
    frames = tmp / 'silence'
    frames.mkdir(parents=True, exist_ok=True)
    n = max(2, int(n))
    rnd = random.Random(11)
    heights = [rnd.randrange(40, 240) for _ in range(200)]
    for i in range(n):
        t = i / max(1, n - 1)
        img = Image.new('RGB', (W, H), NAVY)
        d = ImageDraw.Draw(img)
        _bg(d)
        _stars(d, 5)
        stop = t >= 0.42
        _probe(d, 230, 900, 0.8)
        _centre(d, (230, 762), 'VOYAGER 1', _font(40), SKY_RGB)
        base_y = 900
        scroll = int(i * 2.2) if not stop else int(0.42 * n * 2.2)
        for k in range(22):
            x = 400 + k * 30
            idx = (k + scroll) % len(heights)
            hgt = 6 if stop else heights[idx]
            col = RED_RGB if stop else SKY_RGB
            d.rectangle([x, base_y - hgt, x + 18, base_y + hgt], fill=col)
        if stop:
            u = min(1.0, (t - 0.42) / 0.12)
            _centre(d, (W / 2, 520), 'NO DATA', _font(int(150 + 40 * (1 - u))), RED_RGB)
            _centre(d, (W / 2, 660), '14 NOV 2026 SE SIRF CARRIER TONE', _font(44), WHITE_RGB)
            _centre(d, (W / 2, 1500), 'antenna point hai, transmitter chalu hai', _font(40), SKY_RGB)
            _centre(d, (W / 2, 1560), 'lekin data pack karne wala computer chup', _font(40), SKY_RGB)
        else:
            _centre(d, (W / 2, 520), 'SCIENCE DATA', _font(110), SKY_RGB)
            _centre(d, (W / 2, 660), '14 November tak data beh raha tha', _font(44), (200, 205, 215))
        _tag(d)
        img.save(frames / f'{i:04d}.png')
    return _frames_to_mp4(frames, tmp / 'explainer-silence.mp4', n)


def explainer_fivemonths(n: int, tmp: Path) -> Path:
    """Nov 2023 -> Apr 2024: a five-month strip fills; the same calendar day, three years apart."""
    from PIL import Image, ImageDraw
    frames = tmp / 'fivemonths'
    frames.mkdir(parents=True, exist_ok=True)
    n = max(2, int(n))
    months = ['NOV 23', 'DEC', 'JAN 24', 'FEB', 'MAR', 'APR 24']
    for i in range(n):
        t = i / max(1, n - 1)
        img = Image.new('RGB', (W, H), NAVY)
        d = ImageDraw.Draw(img)
        _bg(d)
        _stars(d, 9)
        _centre(d, (W / 2, 420), '14 NOV 2023', _font(96), WHITE_RGB)
        _centre(d, (W / 2, 530), 'Voyager 1 bolna band kar deta hai', _font(42), SKY_RGB)
        x0, x1, yb = 80, W - 80, 900
        seg = (x1 - x0) / len(months)
        fill = min(1.0, t / 0.7)
        for k, m in enumerate(months):
            xa, xb = x0 + k * seg, x0 + (k + 1) * seg
            d.rectangle([xa + 6, yb, xb - 6, yb + 120], outline=(90, 110, 150), width=3)
            frac = max(0.0, min(1.0, fill * len(months) - k))
            if frac > 0:
                d.rectangle([xa + 6, yb, xa + 6 + (xb - xa - 12) * frac, yb + 120], fill=GOLD_RGB)
            _centre(d, ((xa + xb) / 2, yb + 170), m, _font(40), WHITE_RGB)
        if t > 0.75:
            u = min(1.0, (t - 0.75) / 0.1)
            _centre(d, (W / 2, 1250), '5 MAHINE', _font(int(120 + 30 * (1 - u))), GOLD_RGB)
            _centre(d, (W / 2, 1380), '20 APR 2024: data wapas aaya', _font(42), SKY_RGB)
        _centre(d, (W / 2, 1600), 'theek 3 saal baad, usi din: 14 NOV 2026', _font(40), (200, 205, 215))
        _tag(d)
        img.save(frames / f'{i:04d}.png')
    return _frames_to_mp4(frames, tmp / 'explainer-fivemonths.mp4', n)


def explainer_roundtrip(n: int, tmp: Path) -> Path:
    """A command goes up (24 h), the answer comes down (24 h): 48 hours for one test."""
    from PIL import Image, ImageDraw
    frames = tmp / 'roundtrip'
    frames.mkdir(parents=True, exist_ok=True)
    n = max(2, int(n))
    for i in range(n):
        t = i / max(1, n - 1)
        img = Image.new('RGB', (W, H), NAVY)
        d = ImageDraw.Draw(img)
        _bg(d)
        _stars(d, 3)
        _earth(d, 540, 1500, 130)
        _probe(d, 540, 600, 0.9)
        d.line([(540, 1350), (540, 760)], fill=(50, 70, 110), width=4)
        _centre(d, (540, 1640), 'EARTH', _font(50), SKY_RGB)
        _centre(d, (540, 440), 'VOYAGER 1', _font(50), SKY_RGB)
        if t < 0.5:
            u = t / 0.5
            y = 1350 + (760 - 1350) * u
            d.ellipse([526, y - 14, 554, y + 14], fill=(255, 224, 140))
            label, sub = f'{int(round(24 * u))} GHANTE', 'command jaata hai'
        else:
            u = (t - 0.5) / 0.5
            y = 760 + (1350 - 760) * u
            d.ellipse([526, y - 14, 554, y + 14], fill=(171, 217, 234))
            label, sub = f'{int(round(24 + 24 * u))} GHANTE', 'jawab wapas aata hai'
        _centre(d, (540, 250), label, _font(150), WHITE_RGB)
        _centre(d, (540, 370), sub, _font(44), (200, 205, 215))
        if t >= 0.97:
            _centre(d, (540, 1000), 'EK TEST = 48 GHANTE', _font(60), GOLD_RGB)
        _tag(d)
        img.save(frames / f'{i:04d}.png')
    return _frames_to_mp4(frames, tmp / 'explainer-roundtrip.mp4', n)


def _frames_to_mp4(frames: Path, out: Path, n: int) -> Path:
    run([FF, '-v', 'error', '-y', '-framerate', str(FPS), '-i', str(frames / '%04d.png'),
         '-frames:v', str(n), '-c:v', 'libx264', '-preset', 'veryfast', '-crf', '20',
         '-pix_fmt', 'yuv420p', '-r', str(FPS), str(out)])
    for f in frames.glob('*.png'):
        f.unlink()
    frames.rmdir()
    return out


def build_explainer(kind: str, n: int, tmp: Path) -> Path:
    return {'lightday': explainer_lightday, 'silence': explainer_silence,
            'fivemonths': explainer_fivemonths, 'roundtrip': explainer_roundtrip}[kind](n, tmp)


# ------------------------------------------------------------------ the Short
def build_short(episode: Path, spec: dict, text: str, slots: dict) -> dict:
    key = spec['key']
    tmp = episode / 'final' / f'_{key}'
    outdir = episode / 'final'
    qc = outdir / 'qc'
    tmp.mkdir(parents=True, exist_ok=True)
    qc.mkdir(parents=True, exist_ok=True)
    for stale in tmp.glob('shot-*.mp4'):
        stale.unlink()

    voice_src = episode / spec['voice']
    voice = tmp / 'voice.wav'
    run([FF, '-v', 'error', '-y', '-i', str(voice_src), '-ar', '48000', '-ac', '2',
         '-c:a', 'pcm_s16le', str(voice)])
    total = dur_of(voice)
    if not (20.0 <= total <= 90.0):
        raise RuntimeError(f'{key}: narration is {total:.1f}s; a Short needs 20-90 s')

    shots = spec['shots'] if spec.get('shots') else auto_shots_short(spec, total, slots)
    durs = fit_durations(shots, total)
    nframes, xframes = frame_plan(shots, durs, total)
    PHRASE_METHODS.clear()

    # ---- captions first: callouts and sfx are placed by spoken phrase
    cues = aligned_cues(episode, key, text, dur_of(voice_src))
    capdir = episode / 'captions'
    capdir.mkdir(parents=True, exist_ok=True)
    if cues:
        base_ass, cap_source = capdir / f'{key}-ALIGNED.ass', 'aligned'
    else:
        base_ass, cap_source = capdir / f'{key}-ESTIMATED.ass', 'estimated'
        AC.write_ass(estimated_cues(text, total), base_ass, 'short')
    eff_cues = cues or estimated_cues(text, total)
    callouts = compose_captions(base_ass, eff_cues, spec.get('callouts') or [],
                                capdir / f'{key}-COMPOSED.ass', text, total)  # text = the narration
    sfx_plan = []
    for ev in spec.get('sfx') or []:
        at = float(ev['at']) if 'at' in ev else time_of_phrase(eff_cues, ev['at_text'], text, total)
        at = max(0.0, at - float(ev.get('lead', 0.0)))
        sfx_plan.append({'kind': ev['kind'], 'at': round(at, 3), 'volume': float(ev.get('volume', 0.6)),
                         'lead': float(ev.get('lead', 0.0))})

    # ---- shots: every file has exactly n frames
    files, credits, labels, missing, report_shots = [], [], [], [], []
    max_still = 0.0
    for i, (sh, n) in enumerate(zip(shots, nframes)):
        x = sh.get('x', 'cut')
        if 'explainer' in sh:
            files.append(build_explainer(sh['explainer'], n, tmp))
            credits.append('ORIGINAL ANIMATION')
            labels.append('')
            report_shots.append({'i': i, 'explainer': sh['explainer'], 'frames': n, 'dur': round(n / FPS, 2), 'x': x})
            continue
        src, is_still, credit, label, nasa_id = resolve_shot(sh, slots, tmp)
        if is_still:
            max_still = max(max_still, n / FPS)
        files.append(build_still(f'{key}-{i}', sh, n, src, tmp) if is_still
                     else build_video(f'{key}-{i}', sh, n, src, tmp))
        credits.append(credit)
        labels.append(label)
        if credit == 'ORIGINAL GRAPHIC':
            missing.append(sh['slot'])
        report_shots.append({'i': i, 'slot': sh['slot'], 'nasa_id': nasa_id, 'still': is_still,
                             'move': sh.get('move') if is_still else None, 'dur': round(n / FPS, 2),
                             'x': x, 'credit': credit, 'label': label})

    # ---- xfade chain in frames; one frame of slack keeps ffmpeg 9 from truncating
    cmd = [FF, '-v', 'error', '-y']
    for f in files:
        cmd += ['-i', str(f)]
    fl, prev, cum, starts = [], '[0:v]', nframes[0], [0.0]
    for i in range(1, len(files)):
        off = cum - xframes[i] - 1
        if off < 1:
            raise RuntimeError(f'transition {i} has no room (shot {i - 1} too short)')
        trans = 'fade' if shots[i].get('x', 'cut') == 'cut' else shots[i]['x']
        lbl = f'[x{i}]'
        fl.append(f"{prev}[{i}:v]xfade=transition={trans}:duration={xframes[i] / FPS:.6f}:"
                  f"offset={off / FPS:.6f}{lbl}")
        prev = lbl
        cum = off + nframes[i]
        starts.append(off / FPS)
    durs = [n / FPS for n in nframes]

    title = re.sub(r"[:'%]", ' ', spec['title'])
    title_until = float(spec.get('title_until', 5.0))
    chrome = [
        f"drawbox=x=0:y=0:w=iw:h=190:color=0x101B31@0.74:t=fill",
        f"drawtext=fontfile={FONT}:text='RAAZVERSE':fontsize=56:fontcolor={GOLD}:x=48:y=40",
        f"drawbox=x=0:y=1490:w=iw:h=430:color=0x101B31@0.80:t=fill:enable='lt(t,{title_until})'",
        f"drawbox=x=48:y=1530:w='420*min(1,max(0,t/0.22))':h=9:color={GOLD}:t=fill:enable='lt(t,{title_until})'",
        f"drawtext=fontfile={FONT}:text='{title}':fontsize=76:fontcolor=white:x=48:y=1570:"
        f"alpha='max(0,min(1,({title_until}-t)/0.4))':enable='lt(t,{title_until})'",
        "vignette=PI/5,noise=alls=5:allf=t+u",
    ]
    for st, cr, lab, dd, s in zip(starts, credits, labels, durs, shots):
        if s.get('x', 'cut') == 'cut':
            chrome.append(f"drawbox=x=0:y=0:w=iw:h=ih:color=white@0.22:t=fill:enable='between(t,{st:.3f},{st + 0.04:.3f})'")
        safe = re.sub(r"[:'\\%]", ' ', f'FOOTAGE  /  {cr}' + (f'  -  {lab}' if lab else '')).replace('FOOTAGE  /', 'FOOTAGE /')
        chrome.append(f"drawtext=fontfile={FONT}:text='{safe}':fontsize=28:fontcolor={SKY}:"
                      f"x=w-tw-48:y=118:enable='between(t,{st:.3f},{st + dd:.3f})'")
    # No fade in and no fade out: the hook must be on screen on frame one, and the last
    # frame has to flow straight back into the first so the Short loops.
    chrome.append('format=yuv420p[v]')
    fl.append(f"{prev}{','.join(chrome)}")
    plate = tmp / 'plate.mp4'
    cmd += ['-filter_complex', ';'.join(fl), '-map', '[v]', '-an', '-t', f'{total:.3f}',
            '-r', str(FPS), '-c:v', 'libx264', '-preset', 'veryfast', '-crf', '20',
            '-pix_fmt', 'yuv420p', str(plate)]
    run(cmd)

    # ---- audio: the mood bed ducked under the voice, effects only where the picture moves, -14 LUFS
    # Sound design (owner, 2026-12-06: "har jagah whoosh ajeeb lag raha hai, su su su kar
    # raha hai"). A whoosh on every cut stops being an accent and becomes a continuous hiss,
    # so it is spent only where the picture actually travels: a moving transition gets air, a
    # hard cut stays silent, the opening gets a swell that grows into the first cut, and a
    # callout gets a hit. The bed carries the rhythm in between.
    mood = spec.get('mood', 'mystery')
    if mood not in BED_MOODS:
        raise RuntimeError(f'unknown mood {mood!r}; choose from {", ".join(BED_MOODS)}')
    sfx_all = []
    cuts = [(st, sh) for st, sh in zip(starts[1:], shots[1:]) if st > 0.3]
    for st, sh in cuts:
        kind = TRANSITION_SFX.get(sh.get('x', 'cut'))
        if kind:
            sfx_all.append({'kind': kind, 'at': round(max(0.0, st - 0.16), 3),
                            'volume': 0.34 if kind != 'swell' else 0.30, 'lead': 0.0})
    if cuts:
        sfx_all.append({'kind': 'swell', 'at': round(max(0.0, cuts[0][0] - 1.45), 3), 'volume': 0.42, 'lead': 0.0})
    sfx_all += sfx_plan
    for c in callouts:
        sfx_all.append({'kind': 'impact', 'at': c['at'], 'volume': 0.5, 'lead': 0.0})
    sfx_all.sort(key=lambda e: e['at'])
    for kind, fname in SFX_FILES.items():
        if kind not in SFX_LEN:
            SFX_LEN[kind] = dur_of(AUDIO / fname)
    bed_file = AUDIO / f'bed-{mood}.mp3'
    if not bed_file.exists():
        raise RuntimeError(f'{bed_file} is missing: run `python scripts/make_audio.py --out audio` first')
    acmd = [FF, '-v', 'error', '-y', '-i', str(voice), '-stream_loop', '-1', '-i', str(bed_file)]
    for e in sfx_all:
        acmd += ['-i', str(AUDIO / SFX_FILES[e['kind']])]
    af = ['[0:a]aresample=48000,pan=stereo|c0=c0|c1=c0[voice]', '[1:a]aresample=48000,volume=0.24[bed]',
          '[bed][voice]sidechaincompress=threshold=0.028:ratio=9:attack=12:release=380[duck]']
    labels_in = ['[voice]', '[duck]']
    for k, e in enumerate(sfx_all):
        ms = int(round(e['at'] * 1000))
        ln_ = SFX_LEN[e['kind']]
        if e['kind'] == 'riser' and e.get('lead', 0) > 0.5:
            trim = f'atrim=0:{e["lead"]:.3f},asetpts=PTS-STARTPTS,afade=t=out:st={e["lead"] - 0.3:.3f}:d=0.3,'
        else:
            trim = ''
        af.append(f"[{k + 2}:a]aresample=48000,aformat=channel_layouts=stereo,volume={e['volume']},"
                  f"{trim}adelay={ms}|{ms},apad[s{k}]")
        labels_in.append(f'[s{k}]')
    af.append(f"{''.join(labels_in)}amix=inputs={len(labels_in)}:duration=first:dropout_transition=0:"
              f"normalize=0[mix]")
    mix = tmp / 'mix.wav'
    run(acmd + ['-filter_complex', ';'.join(af), '-map', '[mix]', '-t', f'{total:.3f}', '-c:a', 'pcm_s16le', str(mix)])
    r = run([FF, '-hide_banner', '-nostats', '-i', str(mix), '-af',
             'loudnorm=I=-14:TP=-1.5:LRA=11:print_format=json', '-f', 'null', '-'])
    st = json.loads(r.stderr[r.stderr.rfind('{'):r.stderr.rfind('}') + 1])
    ln = ('loudnorm=I=-14:TP=-1.5:LRA=11:measured_I={input_i}:measured_TP={input_tp}:'
          'measured_LRA={input_lra}:measured_thresh={input_thresh}:offset={target_offset}:'
          'linear=true').format(**st)

    if abs(cum / FPS - total) > 0.3:
        raise RuntimeError(f'picture is {cum / FPS:.2f}s but narration is {total:.2f}s')
    out = outdir / f'{key}-FINAL-1080x1920.mp4'
    composed = capdir / f'{key}-COMPOSED.ass' if callouts else base_ass
    vf = (f"drawbox=x=0:y=1912:w='iw*min(1,t/{total})':h=8:color={GOLD}@0.85:t=fill,"
          f"ass={composed}:fontsdir={FONTS_DIR}")
    run([FF, '-v', 'error', '-y', '-i', str(plate), '-i', str(mix), '-vf', vf, '-af', ln,
         '-c:v', 'libx264', '-preset', 'veryfast', '-crf', '21', '-pix_fmt', 'yuv420p',
         '-r', str(FPS), '-c:a', 'aac', '-b:a', '192k', '-ar', '48000',
         '-movflags', '+faststart', str(out)])
    chk = subprocess.run([FF, '-v', 'error', '-xerror', '-i', str(out), '-f', 'null', '-'],
                         capture_output=True, timeout=900)
    if chk.returncode:
        raise RuntimeError(f'{key} failed full decode')

    # ---- QC: one frame per 3.5 s on a contact sheet, plus three full-size frames
    sheet = []
    for k, t in enumerate(np_arange(1.0, total, 3.5)):
        f = qc / f'{key}-f{k:02d}.jpg'
        grab_frame(out, t, f, width=270)
        sheet.append((f, t))
    for t in (1.0, total * 0.5, total - 1.5):
        grab_frame(out, t, qc / f'{key}-{t:05.1f}.jpg')
    contact_sheet(sheet, qc / f'{key}-sheet.jpg')
    for f, _ in sheet:
        f.unlink()
    for f in tmp.glob('shot-*.mp4'):
        f.unlink()
    print(f'  {key} {total:.2f}s, {len(shots)} shots (longest still {max_still:.2f}s), '
          f'captions {cap_source}, {len(callouts)} callouts, {len(sfx_all)} sfx -> {out.name} {out.stat().st_size} bytes', flush=True)
    return {'key': key, 'output': str(out.relative_to(ROOT)), 'duration_s': round(total, 2),
            'captions': cap_source, 'mood': mood, 'shots': report_shots,
            'max_still_s': round(max_still, 2), 'missing_slots': missing, 'callouts': callouts, 'sfx': sfx_all,
            'credits': sorted(set(credits)), 'words': len(text.split()),
            'phrase_sync': list(PHRASE_METHODS), 'captions_source': cap_source}


def grab_frame(video: Path, t: float, out: Path, width: int | None = None):
    """One frame at t as JPEG. ffmpeg writes PNG (any YUV range), Pillow writes the JPEG:
    recent ffmpeg builds refuse limited-range YUV for the mjpeg encoder."""
    from PIL import Image
    out.parent.mkdir(parents=True, exist_ok=True)
    png = out.with_suffix('.png')
    run([FF, '-v', 'error', '-y', '-ss', f'{t:.2f}', '-i', str(video), '-frames:v', '1',
         '-update', '1', str(png)])
    img = Image.open(png).convert('RGB')
    if width and img.width > width:
        img = img.resize((width, round(img.height * width / img.width)), Image.Resampling.LANCZOS)
    img.save(out, quality=85)
    png.unlink()


def np_arange(a, b, step):
    out = []
    while a < b:
        out.append(a)
        a += step
    return out


def contact_sheet(frames: list, out: Path, cols: int = 6):
    from PIL import Image, ImageDraw
    if not frames:
        return
    ims = [Image.open(f).convert('RGB') for f, _ in frames]
    w, h = ims[0].size
    rows = (len(ims) + cols - 1) // cols
    sheet = Image.new('RGB', (cols * w + (cols + 1) * 6, rows * h + (rows + 1) * 6), (30, 30, 36))
    d = ImageDraw.Draw(sheet)
    for i, (im, (_, t)) in enumerate(zip(ims, frames)):
        x = 6 + (i % cols) * (w + 6)
        y = 6 + (i // cols) * (h + 6)
        sheet.paste(im, (x, y))
        d.rectangle([x + w - 62, y, x + w, y + 22], fill=(0, 0, 0))
        d.text((x + w - 58, y + 4), f'{t:.1f}s', font=_font(16), fill=GOLD_RGB)
    sheet.save(out, quality=85)


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.split('\n\n')[0])
    ap.add_argument('--episode', required=True, help='episode directory inside production/')
    ap.add_argument('--key', help='only this short (default: every short in shorts.json)')
    ap.add_argument('--align', action='store_true', help='only word-time the captions (needs faster-whisper)')
    ap.add_argument('--render', action='store_true', help='render (default unless --align is given alone)')
    ap.add_argument('--model', default=os.environ.get('WHISPER_MODEL', 'medium'))
    ap.add_argument('--language', default=os.environ.get('WHISPER_LANGUAGE', 'auto'))
    args = ap.parse_args()
    episode = Path(args.episode) if Path(args.episode).is_absolute() else ROOT / args.episode
    specs = [s for s in load_plan(episode) if not args.key or s['key'] == args.key]
    if not specs:
        raise SystemExit(f'no short named {args.key} in {episode}/shorts.json')
    languages = ('en', 'hi') if args.language == 'auto' else (args.language,)
    do_render = args.render or not args.align
    results = []
    for spec in specs:
        text = narration_text(episode, spec)
        try:
            if args.align:
                align(episode, spec, text, args.model, languages)
            if do_render:
                results.append(build_short(episode, spec, text, manifest_slots(episode)))
        except BaseException:
            # Workflow logs are not readable from every machine: keep the traceback in a
            # file the provenance commit can carry, so a failed render can still be diagnosed.
            diag = episode / 'final' / 'diagnostic.txt'
            diag.parent.mkdir(parents=True, exist_ok=True)
            diag.write_text(traceback.format_exc(), encoding='utf-8')
            raise
    if do_render:
        rp = episode / 'final' / 'render-report.json'
        rp.parent.mkdir(parents=True, exist_ok=True)
        rp.write_text(json.dumps({'episode': episode.name, 'shorts': results}, indent=1), encoding='utf-8')
    return 0


if __name__ == '__main__':
    sys.exit(main())
