"""Offline production helpers; timings and metadata require editorial validation."""
import math
import re
from pathlib import Path


def subtitles(sentences, duration_seconds, output):
    """Estimate SRT timings proportionally to text length, not forced alignment."""
    if not sentences or any(not isinstance(s, str) or not s.strip() or '\n' in s for s in sentences):
        raise ValueError('provide nonempty single-line sentences')
    if type(duration_seconds) not in (int, float) or not math.isfinite(duration_seconds) or duration_seconds <= 0:
        raise ValueError('positive finite duration required')
    total_ms = round(duration_seconds * 1000)
    weights = [len(s.strip()) for s in sentences]
    if total_ms < len(weights): raise ValueError('duration too short for captions')
    def timestamp(ms):
        h, ms = divmod(ms, 3600000); m, ms = divmod(ms, 60000); sec, ms = divmod(ms, 1000)
        return f'{h:02}:{m:02}:{sec:02},{ms:03}'
    entries, elapsed, cumulative = [], 0, 0
    for i, (sentence, weight) in enumerate(zip(sentences, weights), 1):
        cumulative += weight
        end = total_ms if i == len(weights) else round(total_ms * cumulative / sum(weights))
        if end <= elapsed: raise ValueError('duration too short for captions')
        entries.append(f'{i}\n{timestamp(elapsed)} --> {timestamp(end)}\n{sentence.strip()}\n')
        elapsed = end
    path = Path(output); path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text('\n'.join(entries), encoding='utf-8')
    return str(path)


def metadata(title, description, tags, thumbnail_text, playlist):
    if not all(isinstance(x, str) and x.strip() for x in (title, description, thumbnail_text, playlist)):
        raise ValueError('title, description, thumbnail text and playlist are required')
    if len(title) > 100: raise ValueError('title exceeds 100 characters')
    if not isinstance(tags, list) or any(not isinstance(x, str) or not x.strip() for x in tags):
        raise ValueError('tags must be nonempty strings')
    if len(tags) > 15: raise ValueError('too many tags')
    hashtags = ['#' + re.sub(r'\W+', '', t, flags=re.UNICODE) for t in tags[:3]]
    return {'title': title.strip(), 'description': description.strip(), 'tags': tags,
            'hashtags': hashtags, 'thumbnail_text': thumbnail_text, 'playlist': playlist,
            'note': 'Supplied by operator; accuracy and rights not verified.'}
