#!/usr/bin/env python3
"""Word-timed captions by forced alignment, zero budget.

Given a narration audio file and the exact script it speaks, run faster-whisper
(CTranslate2, CPU, int8) with word timestamps, then align the recognised words to the
script tokens with a monotonic dynamic program. A matched script token takes the
recogniser's times; unmatched tokens are interpolated between their matched neighbours
in proportion to their length. The output is an ASS caption file with the same style and
the same cue text as the estimated captions, so the picture looks identical and only the
timing improves. A JSON report records per-scene coverage so a weak alignment is visible,
never silent.

Rule for renderers: use an aligned file only when its report carries the same
`episode_hash` as the current script and voice files. Scenes whose coverage stayed below
the minimum keep the estimate. If faster-whisper is missing, or the whole episode aligns
poorly, nothing is written for the renderer to pick up and the estimate is used.

faster-whisper is optional at import time: the pure functions are importable and tested
without it. Devanagari output (language 'hi') is romanised before matching, so either
recognition language can be aligned against the Roman-script Hinglish script.
"""
from __future__ import annotations

import argparse
import datetime as dt
import hashlib
import json
import os
import re
import subprocess
import sys
from pathlib import Path

MATCH_MIN = 0.6      # Levenshtein ratio for two tokens to count as the same word
MIN_COVERAGE = 0.25  # matched script tokens / all script tokens, per scene
GAP = -0.2           # skipping a script token
LEFT = -0.02         # skipping a recognised word
PRIOR = 0.35         # pull toward the diagonal (expected position)
HOLD = 0.30          # seconds a cue stays after its last word ends
LEAD = 0.10          # estimate fallback: first cue starts this late in a scene
TAIL = 0.55          # seconds of scene padding after the narration (plan tail_pad)
RATE_MIN, RATE_MAX = 6.0, 24.0   # chars per second a cue can really be spoken at
MIN_CUE = 0.3        # a cue shorter than this is a pile-up, not speech

STYLES = {
    'long': {'playres': (1920, 1080),
             'style': 'Style: Cap,Noto Sans Devanagari,42,&H00FFFFFF,&H00FFFFFF,'
                      '&H96000000,&H96000000,1,0,0,0,100,100,0,0,1,2.4,1.2,2,60,60,196,1'},
    'short': {'playres': (1080, 1920),
              'style': 'Style: Cap,Noto Sans Devanagari,68,&H00FFFFFF,&H00FFFFFF,'
                       '&H96000000,&H96000000,1,0,0,0,100,100,0,0,1,3.0,1.4,2,60,60,450,1'},
}

# ------------------------------------------------------------------ text
_VOWELS = {'अ': 'a', 'आ': 'aa', 'इ': 'i', 'ई': 'i', 'उ': 'u', 'ऊ': 'u', 'ऋ': 'ri',
           'ए': 'e', 'ऐ': 'ai', 'ओ': 'o', 'औ': 'au'}
_MATRAS = {'ा': 'a', 'ि': 'i', 'ी': 'i', 'ु': 'u', 'ू': 'u', 'ृ': 'ri', 'े': 'e',
           'ै': 'ai', 'ो': 'o', 'ौ': 'au'}
_SIGNS = {'ं': 'n', 'ँ': 'n', 'ः': 'h'}   # added after the vowel, they do not replace it
_CONSONANTS = {'क': 'k', 'ख': 'kh', 'ग': 'g', 'घ': 'gh', 'ङ': 'ng', 'च': 'ch', 'छ': 'chh',
               'ज': 'j', 'झ': 'jh', 'ञ': 'ny', 'ट': 't', 'ठ': 'th', 'ड': 'd', 'ढ': 'dh',
               'ण': 'n', 'त': 't', 'थ': 'th', 'द': 'd', 'ध': 'dh', 'न': 'n', 'प': 'p',
               'फ': 'ph', 'ब': 'b', 'भ': 'bh', 'म': 'm', 'य': 'y', 'र': 'r', 'ल': 'l',
               'व': 'v', 'श': 'sh', 'ष': 'sh', 'स': 's', 'ह': 'h', 'ळ': 'l'}
_NUKTA = {'ज': 'z', 'फ': 'f', 'क': 'q', 'ग': 'gh', 'ड': 'r', 'ढ': 'rh'}
_DEVANAGARI = set(_VOWELS) | set(_MATRAS) | set(_SIGNS) | set(_CONSONANTS) | {'्', '़'}


def to_roman(text):
    """Devanagari to a plain Roman transliteration; other scripts pass through.

    Written the way Hinglish is usually typed: मंगल -> mangal, ज़िंदगी -> zindagi,
    जाता -> jaata. A word-final consonant loses its inherent vowel.
    """
    out, i, n = [], 0, len(text)
    while i < n:
        ch = text[i]
        if ch in _CONSONANTS:
            base = _CONSONANTS[ch]
            j = i + 1
            if j < n and text[j] == '़':                 # nukta: Persian sounds
                base = _NUKTA.get(ch, base)
                j += 1
            if j < n and text[j] == '्':                 # virama: no inherent vowel
                out.append(base)
                i = j + 1
                continue
            if j < n and text[j] in _MATRAS:
                out.append(base + _MATRAS[text[j]])
                i = j + 1
                continue
            if j < n and text[j] in _SIGNS:               # anusvara keeps the inherent vowel
                out.append(base + 'a' + _SIGNS[text[j]])
                i = j + 1
                continue
            word_end = j >= n or text[j] not in _DEVANAGARI
            out.append(base if word_end else base + 'a')
            i = j
            continue
        if ch in _VOWELS:
            out.append(_VOWELS[ch])
        elif ch in _MATRAS:
            out.append(_MATRAS[ch])
        elif ch in _SIGNS:
            out.append(_SIGNS[ch])
        elif ch in ('्', '़', 'ऽ'):
            pass
        elif ch in ('।', '॥'):
            out.append('.')
        else:
            out.append(ch)
        i += 1
    return ''.join(out)


def norm(token):
    return ''.join(ch for ch in to_roman(token).lower() if ch.isalnum())


def similarity(a, b, _cache={}):
    """1.0 for equal tokens; Levenshtein ratio for long ones; short tokens exact only."""
    if not a or not b:
        return 0.0
    key = (a, b)
    if key in _cache:
        return _cache[key]
    if a == b:
        s = 1.0
    elif len(a) <= 3 or len(b) <= 3:
        s = 0.0
    elif abs(len(a) - len(b)) * 2 > max(len(a), len(b)):
        s = 0.0
    else:
        prev = list(range(len(b) + 1))
        for ia, ca in enumerate(a, 1):
            cur = [ia]
            for ib, cb in enumerate(b, 1):
                cur.append(min(prev[ib] + 1, cur[ib - 1] + 1, prev[ib - 1] + (ca != cb)))
            prev = cur
        s = 1.0 - prev[-1] / max(len(a), len(b))
    if len(_cache) < 50000:
        _cache[key] = s
    return s


def split_sentences(text, max_chars=78):
    """Identical to the renderers' cue splitter, so cue text does not change."""
    parts = [p.strip() for p in re.split(r'(?<=[.!?])\s+', text) if p.strip()]
    out = []
    for p in parts:
        while len(p) > max_chars:
            cut = max(p.rfind(' ', 0, max_chars), 40)
            out.append(p[:cut].strip())
            p = p[cut:].strip()
        if p:
            out.append(p)
    return out


def narration_texts(script_path):
    """The [NARRATOR] blocks of script.md, in document order."""
    md = Path(script_path).read_text(encoding='utf-8')
    blocks = []
    for chunk in re.split(r'^## ', md, flags=re.M)[1:]:
        if '[NARRATOR]' not in chunk:
            continue
        body = chunk.split('[NARRATOR]', 1)[1]
        body = re.split(r'\n\[[A-Z ]+\]', body)[0]
        blocks.append(' '.join(p.strip() for p in body.split('\n\n') if p.strip()))
    return blocks


def episode_hash(texts, voice_durs):
    payload = json.dumps([[t, round(float(d), 3)] for t, d in zip(texts, voice_durs)],
                         ensure_ascii=False)
    return hashlib.sha1(payload.encode('utf-8')).hexdigest()[:12]


# ------------------------------------------------------------------ alignment
def align_tokens(tokens, heard):
    """Monotonic alignment of normalised script tokens against recognised words.

    tokens: list of normalised strings. heard: list of (word, start, end).
    Returns one (start, end) or None per script token.
    """
    heard = [(norm(h[0]), h[1], h[2]) for h in heard]   # Devanagari, case, punctuation
    n, m = len(tokens), len(heard)
    if n == 0:
        return []
    if m == 0:
        return [None] * n
    dp = [[0.0] * (m + 1) for _ in range(n + 1)]
    tb = [[0] * (m + 1) for _ in range(n + 1)]
    for i in range(1, n + 1):
        dp[i][0], tb[i][0] = GAP * i, 1
    for j in range(1, m + 1):
        dp[0][j], tb[0][j] = LEFT * j, 2
    for i in range(1, n + 1):
        a = tokens[i - 1]
        for j in range(1, m + 1):
            best, move = dp[i - 1][j] + GAP, 1
            left = dp[i][j - 1] + LEFT
            if left > best:
                best, move = left, 2
            s = similarity(a, heard[j - 1][0])
            if s >= MATCH_MIN:
                diag = dp[i - 1][j - 1] + (s - 0.45) - PRIOR * abs(i / n - j / m)
                if diag > best:
                    best, move = diag, 0
            dp[i][j], tb[i][j] = best, move
    times = [None] * n
    i, j = n, m
    while i > 0 and j > 0:
        move = tb[i][j]
        if move == 0:
            times[i - 1] = (heard[j - 1][1], heard[j - 1][2])
            i, j = i - 1, j - 1
        elif move == 1:
            i -= 1
        else:
            j -= 1
    return times


def interpolate(times, lengths, total=None):
    """Fill unmatched tokens proportionally between anchors; bounded by total."""
    n = len(times)
    if n == 0:
        return []
    out = [None] * n
    anchors = [i for i, t in enumerate(times) if t is not None]
    if not anchors:
        end = total if total else sum(lengths) / 15.0
        return _spread(0.0, end, lengths)
    for i in anchors:
        out[i] = times[i]
    first, last = anchors[0], anchors[-1]
    if first > 0:
        span = max(0.2, times[first][0])
        filled = _spread(0.0, span, lengths[:first])
        for k in range(first):
            out[k] = filled[k]
    for a, b in zip(anchors, anchors[1:]):
        if b - a > 1:
            span = max(0.1, times[b][0] - times[a][1])
            filled = _spread(times[a][1], times[a][1] + span, lengths[a + 1:b])
            for k in range(a + 1, b):
                out[k] = filled[k - a - 1]
    if last < n - 1:
        start = times[last][1]
        if total and total > start:
            end = total
        else:
            end = start + sum(lengths[last + 1:]) / 15.0
        filled = _spread(start, end, lengths[last + 1:])
        for k in range(last + 1, n):
            out[k] = filled[k - last - 1]
    return out


def _spread(start, end, lengths):
    """Distribute [start, end) over tokens in proportion to their lengths."""
    if not lengths:
        return []
    total_len = float(sum(lengths)) or 1.0
    out, t = [], start
    span = max(0.0, end - start)
    for length in lengths:
        d = span * length / total_len
        out.append((t, t + d))
        t += d
    return out


def cues_for(text, times, total=None, hold=HOLD):
    """Cue per sentence chunk: start at its first word, hold after its last word."""
    cues, idx = [], 0
    for chunk in split_sentences(text):
        k = len(chunk.split())
        if k == 0 or idx + k > len(times):
            break
        start, end = times[idx][0], times[idx + k - 1][1] + hold
        cues.append([start, end, chunk])
        idx += k
    for i, cue in enumerate(cues):
        if i + 1 < len(cues):
            cue[1] = min(cue[1], cues[i + 1][0] - 0.04)
        elif total:
            cue[1] = min(cue[1], total - 0.02)
        cue[1] = max(cue[1], cue[0] + 0.4)
        if total:
            cue[1] = min(cue[1], total)
    return cues


def estimate_cues(text, scene_dur, lead=LEAD):
    """The renderers' character-weight estimate, reproduced for fallback scenes."""
    sents = split_sentences(text)
    if not sents:
        return []
    weights = [max(6, len(s)) for s in sents]
    wsum, t, span = sum(weights), lead, max(0.5, scene_dur - 0.25)
    cues = []
    for s, w in zip(sents, weights):
        cd = span * w / wsum
        cues.append([t, min(t + cd - 0.06, scene_dur), s])
        t += cd
    return cues


def align_words(text, heard, total=None):
    """Pure alignment of a script text against recognised words; returns a dict."""
    words = text.split()
    tokens = [norm(w) for w in words]
    lengths = [max(1, len(w)) for w in words]
    times = align_tokens(tokens, heard)
    matched = sum(t is not None for t in times)
    coverage = matched / max(1, len(tokens))
    full = interpolate(times, lengths, total)
    return {'coverage': coverage, 'anchors': matched, 'tokens': len(tokens),
            'heard': len(heard), 'cues': cues_for(text, full, total)}


# ------------------------------------------------------------------ whisper
_TRANSCRIBERS = {}


def load_transcriber(model_size='medium', language='en', compute_type='int8'):
    """Return fn(audio_path) -> [(word, start, end), ...]; the model is loaded once."""
    key = (model_size, language, compute_type)
    if key in _TRANSCRIBERS:
        return _TRANSCRIBERS[key]
    from faster_whisper import WhisperModel  # optional dependency
    model = WhisperModel(model_size, device='cpu', compute_type=compute_type)

    def transcribe(path):
        segments, _info = model.transcribe(str(path), language=language, beam_size=1,
                                           word_timestamps=True, vad_filter=False,
                                           condition_on_previous_text=False)
        heard = []
        for seg in segments:
            for w in seg.words or []:
                n = norm(w.word)
                if n:
                    heard.append((n, float(w.start), float(w.end)))
        return heard

    _TRANSCRIBERS[key] = transcribe
    return transcribe


def plausible(a, b, t):
    """Could this text really be spoken between a and b?"""
    d = b - a
    if d < MIN_CUE:
        return False
    return len(t) < 20 or RATE_MIN <= len(t) / d <= RATE_MAX


def spread(sentences, start, end):
    """Place sentences between start and end in proportion to their length."""
    weights = [max(12, len(s)) for s in sentences]
    wsum, t, out = sum(weights), start, []
    for s, w in zip(sentences, weights):
        d = (end - start) * w / wsum
        out.append([t, t + d - 0.04, s])
        t += d
    if out:
        out[-1][1] = end
    return out


def retime(cues, total):
    """Keep the plausible leading cues as aligned; re-spread the rest over the time left.

    Forced alignment on Hinglish drifts inside long scenes: one wrong anchor late in
    the audio squeezes every later sentence into the last few milliseconds. Walking
    back one cue at a time until the remaining tail fits at a speakable rate keeps
    the good part and estimates only the broken part. Returns (cues, kept, mode):
    mode 'aligned' (nothing changed), 'hybrid' (tail re-spread) or 'estimated'
    (nothing plausible; cues is None and the caller uses estimate_cues).
    """
    k = next((i for i, (a, b, t) in enumerate(cues) if not plausible(a, b, t)), len(cues))
    while k > 0:
        tail = [t for _, _, t in cues[k:]]
        start = cues[k - 1][1] + 0.04
        if sum(len(t) for t in tail) / max(0.1, total - start) <= RATE_MAX:
            break
        k -= 1
    if k == len(cues):
        return [list(c) for c in cues], k, 'aligned'
    if k == 0:
        return None, 0, 'estimated'
    return [list(c) for c in cues[:k]] + spread(tail, cues[k - 1][1] + 0.04, total), k, 'hybrid'


def align_audio(audio_path, text, total, transcribe, min_coverage=MIN_COVERAGE):
    res = align_words(text, transcribe(audio_path), total)
    res['ok'] = res['coverage'] >= min_coverage and bool(res['cues'])
    return res


# ------------------------------------------------------------------ output
def _ts(x):
    x = max(0.0, float(x))
    return f'{int(x // 3600)}:{int((x % 3600) // 60):02d}:{x % 60:05.2f}'


def _ass_text(txt):
    return str(txt).replace('\\', '/').replace('{', '(').replace('}', ')').replace('\n', ' ')


def write_ass(cues, path, style='long'):
    w, h = STYLES[style]['playres']
    head = ['[Script Info]', 'ScriptType: v4.00+', f'PlayResX: {w}', f'PlayResY: {h}',
            'WrapStyle: 0', 'ScaledBorderAndShadow: yes', '', '[V4+ Styles]',
            'Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, '
            'OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, '
            'ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, '
            'Alignment, MarginL, MarginR, MarginV, Encoding',
            STYLES[style]['style'], '', '[Events]',
            'Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, '
            'Effect, Text']
    body = [f'Dialogue: 0,{_ts(a)},{_ts(b)},Cap,,0,0,0,,{_ass_text(t)}' for a, b, t in cues]
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text('\n'.join(head + body) + '\n', encoding='utf-8')
    return path


def audio_duration(path, ff):
    r = subprocess.run([ff, '-hide_banner', '-i', str(path)], capture_output=True, text=True)
    m = re.search(r'Duration: (\d+):(\d+):(\d+\.\d+)', r.stderr)
    if not m:
        raise RuntimeError(f'cannot read duration: {path}')
    h, mi, s = m.groups()
    return int(h) * 3600 + int(mi) * 60 + float(s)


def ffmpeg_exe():
    import imageio_ffmpeg
    return imageio_ffmpeg.get_ffmpeg_exe()


def align_episode(episode, model_size='medium', languages=('en', 'hi'),
                  min_coverage=MIN_COVERAGE, tail=TAIL):
    """Align every scene of an episode. Returns (report, cues, hash)."""
    ep = Path(episode)
    plan = json.loads((ep / 'scenes.json').read_text(encoding='utf-8'))
    scenes = plan['scenes']
    tail = float(plan.get('tail_pad', tail))
    texts = narration_texts(ep / 'script.md')
    if len(texts) < len(scenes):
        raise RuntimeError(f'script has {len(texts)} narration blocks, plan has {len(scenes)} scenes')
    ff = ffmpeg_exe()
    voice_durs = [audio_duration(ep / 'voice' / s['voice'], ff) for s in scenes]
    h = episode_hash(texts[:len(scenes)], voice_durs)

    per_scene, cues, clock = [], [], 0.0
    for i, s in enumerate(scenes):
        text, vd = texts[i], voice_durs[i]
        scene_dur = round(vd + tail, 3)
        best = None
        for lang in languages:   # stop at the first language that reaches the minimum
            res = align_audio(ep / 'voice' / s['voice'], text, vd,
                              load_transcriber(model_size, lang), min_coverage)
            best = dict(res, language=lang) if best is None or res['coverage'] > best['coverage'] else best
            if res['ok']:
                break
        mode, kept, scene_cues = 'estimated', 0, estimate_cues(text, scene_dur)
        if best['ok']:
            scene_cues, kept, mode = retime(best['cues'], vd)
            if mode == 'estimated':
                scene_cues, kept = estimate_cues(text, scene_dur), 0
        cues.extend([clock + a, clock + b, txt] for a, b, txt in scene_cues)
        per_scene.append({'scene': s['n'], 'voice': s['voice'], 'mode': mode,
                          'cues': len(scene_cues), 'cues_aligned': kept,
                          'coverage': round(best['coverage'], 3),
                          'anchors': best['anchors'], 'tokens': best['tokens'],
                          'heard': best['heard'], 'language': best['language'],
                          'voice_dur': round(vd, 3)})
        print(f"  scene {s['n']:02} {mode:9} coverage {best['coverage']:.0%} "
              f"({best['anchors']}/{best['tokens']} tokens, lang {best['language']})"
              + (f", tail re-spread from cue {kept + 1}/{len(scene_cues)}" if mode == 'hybrid' else ''),
              flush=True)
        clock += scene_dur

    hybrid = sum(1 for p in per_scene if p['mode'] == 'hybrid')
    aligned = sum(1 for p in per_scene if p['mode'] != 'estimated')   # word-timed, fully or partly
    tok = sum(p['tokens'] for p in per_scene) or 1
    overall = sum(p['anchors'] for p in per_scene) / tok
    ok = aligned * 2 >= len(per_scene) and overall >= min_coverage
    report = {'episode': ep.name, 'generated_at': dt.datetime.now(dt.timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ'),
              'model': model_size, 'languages': list(languages), 'min_coverage': min_coverage,
              'episode_hash': h, 'ok': ok, 'aligned_scenes': aligned, 'hybrid_scenes': hybrid,
              'scenes': len(per_scene),
              'overall_coverage': round(overall, 3), 'cues': len(cues), 'per_scene': per_scene}
    return report, cues, h


def main(argv=None):
    ap = argparse.ArgumentParser(description='Word-timed captions by forced alignment')
    ap.add_argument('--episode', default='production/02-mars-life')
    ap.add_argument('--model', default=os.environ.get('WHISPER_MODEL', 'medium'))
    ap.add_argument('--language', default=os.environ.get('WHISPER_LANGUAGE', 'auto'),
                    help="'auto' tries en then hi per scene and keeps the better; or one code")
    ap.add_argument('--min-coverage', type=float, default=MIN_COVERAGE)
    args = ap.parse_args(argv)
    langs = ('en', 'hi') if args.language == 'auto' else (args.language,)
    report, cues, _ = align_episode(args.episode, args.model, langs, args.min_coverage)
    capdir = Path(args.episode) / 'captions'
    capdir.mkdir(parents=True, exist_ok=True)
    (capdir / 'long-ALIGNED.json').write_text(json.dumps(report, indent=1), encoding='utf-8')
    ass = capdir / 'long-ALIGNED.ass'
    if report['ok']:
        write_ass(cues, ass, 'long')
        print(f"ALIGNED ok: {report['aligned_scenes']}/{report['scenes']} scenes, "
              f"overall coverage {report['overall_coverage']:.0%}, {len(cues)} cues -> {ass}")
        return 0
    if ass.exists():
        ass.unlink()
    print(f"ALIGNED not good enough: {report['aligned_scenes']}/{report['scenes']} scenes, "
          f"overall coverage {report['overall_coverage']:.0%}; renderer will use the estimate")
    return 2


if __name__ == '__main__':
    sys.exit(main())
