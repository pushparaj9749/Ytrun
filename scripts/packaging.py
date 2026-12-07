"""Titles and descriptions that are written to be found and clicked, and checked before upload.

The rules here are not taste, they are the 2026 publishing research distilled into code, so
every video gets the same treatment instead of depending on who wrote it that day:

* A Shorts title is an index entry, not the hook (the spoken first line is the hook). The
  searchable phrase goes first, because the mobile Shorts feed truncates around 40
  characters and search weights the front of the string.
* 30-50 characters is the sweet spot across niches; 100 is the hard limit. Four to six words
  is the band that performs best once hashtags are excluded.
* Curiosity language ("the real reason", "what nobody tells you") is the one pattern that
  transfers across every niche and channel size. Numbers also work. Use one pattern per
  title; stacking a number and a question reads as cluttered.
* ALL CAPS helps gaming and entertainment and hurts education, and this channel is education.
* The first line of the description carries the most search weight: restate the subject in a
  plain sentence, then add the specific detail. Two or three sentences, not a keyword wall.
* Three to five hashtags, all on-topic, in the description and not the title. No #viral, no
  #fyp, no country tags. #Shorts is optional: the format (vertical, under three minutes) is
  what makes a Short, not the tag.
* Never promise something the video does not show. A mismatch reads as a retention signal.

Sources: vidIQ "How to Write the Best Titles for YouTube Shorts"; Sycamore "How to Write
Descriptions and Titles for YouTube Shorts That Get Found"; ScaleLab "41 Tips"; AIR title
research across 18,000 channels (30-50 characters, curiosity language). Recorded in
brand/editing-playbook.md.

    python scripts/packaging.py --episode production/04-something   # validate publish.json
"""
from __future__ import annotations

import argparse
import json
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent

TITLE_SOFT = 50          # sweet spot across niches
TITLE_HARD = 60          # keep the search phrase visible before the ~40 char feed cut
TITLE_LIMIT = 100        # YouTube's own limit
FRONT_LOAD = 40          # what the mobile Shorts feed shows before the ellipsis
DESC_LIMIT_BYTES = 5000
HASHTAG_MAX = 5
BANNED_HASHTAGS = {'#viral', '#fyp', '#foryou', '#trending', '#short', '#india', '#hindustan'}
# Agency and mission acronyms are not shouting; "SHOCKING" is.
ACRONYMS = {'NASA', 'ISRO', 'ESA', 'JPL', 'JWST', 'GPS', 'ISS', 'UFO', 'UFOs', 'FDS', 'DSN', 'AI',
            'LRO', 'MMX', 'HLS', 'SLS', 'LEO', 'GTO', 'DART', 'HERA'}
CURIOUS = ('asli wajah', 'koi nahi batata', 'sach', 'raaz', 'kyun', 'kaise', 'kya', 'kitna',
           'the real reason', 'nobody tells you', 'secret', 'truth', 'why', 'how')


def _len(s: str) -> int:
    return len(s)


def build_title(subject: str, hook: str, number: str | None = None) -> str:
    """Compose a title: searchable subject first, then one curiosity element.

    `subject` is what people type into search ("Voyager 1"). `hook` is the reason to click
    ("bolna kyun band kar diya"). `number` optionally leads with a concrete figure, which is
    the other pattern that performs - but only one of the two is used, never both.
    """
    subject, hook = subject.strip(), hook.strip().rstrip('?!.')
    if not subject or not hook:
        raise ValueError('a title needs both a searchable subject and a hook')
    candidates = [f'{subject}: {hook}', f'{subject} {hook}?']
    if number:
        candidates.insert(0, f'{number} {subject} {hook}')
    best = None
    for c in candidates:
        c = re.sub(r'\s+', ' ', c).strip()
        if _len(c) <= TITLE_SOFT and (best is None or _len(c) > _len(best)):
            best = c
    return best or min(candidates, key=_len)


def check_title(title: str, subject: str) -> list[str]:
    """Return the problems with a title; an empty list means it may be uploaded."""
    problems = []
    t = title.strip()
    if not t:
        return ['title is empty']
    if _len(t) > TITLE_LIMIT:
        problems.append(f'title is {_len(t)} characters; the limit is {TITLE_LIMIT}')
    if _len(t) > TITLE_HARD:
        problems.append(f'title is {_len(t)} characters; keep it under {TITLE_HARD} so the '
                        f'search phrase survives the mobile truncation')
    low = t.lower()
    if subject and subject.lower() not in low[:FRONT_LOAD]:
        problems.append(f'the searchable phrase {subject!r} is not inside the first '
                        f'{FRONT_LOAD} characters')
    caps = [w for w in t.split() if len(w) > 3 and w.isupper() and w.strip('?!,.') not in ACRONYMS]
    if caps:
        problems.append(f'ALL CAPS hurts education titles: {", ".join(caps)}')
    if t.count('?') + t.count('!') > 1:
        problems.append('more than one question or exclamation mark')
    if not any(k in low for k in CURIOUS) and not re.search(r'\d', t) and '?' not in t:
        problems.append('no curiosity signal and no number: give the viewer a reason to click')
    if re.search(r'\b(shocking|unbelievable|you won.?t believe)\b', low):
        problems.append('clickbait phrasing that the video cannot deliver on')
    return problems


def build_description(subject: str, first_line: str, detail: str, credits: list[str],
                      sources: list[str], hashtags: list[str], status_date: str,
                      extra: str = '') -> str:
    """Two or three plain sentences, then the housekeeping a viewer or a reviewer needs."""
    body = f'{first_line.strip()} {detail.strip()}'.strip()
    parts = [body]
    if extra:
        parts.append(extra.strip())
    parts.append('FOOTAGE AND IMAGERY\n' + '\n'.join(f'- {c}' for c in credits))
    parts.append(f'DISCLOSURE\nNarration is an AI voice reading an original script. Thumbnail '
                 f'artwork is AI-generated; the text on it is real. Every current claim is as '
                 f'of {status_date}; check the sources below before repeating it.')
    if sources:
        parts.append('SOURCES\n' + '\n'.join(f'- {s}' for s in sources))
    tags = ' '.join(hashtags)
    return '\n\n'.join(parts) + (f'\n\n{tags}' if tags else '')


def check_description(desc: str, subject: str) -> list[str]:
    problems = []
    if not desc.strip():
        return ['description is empty']
    raw = desc.encode('utf-8')
    if len(raw) > DESC_LIMIT_BYTES:
        problems.append(f'description is {len(raw)} bytes; the limit is {DESC_LIMIT_BYTES}')
    if '<' in desc or '>' in desc:
        problems.append('the description may not contain < or >')
    first = desc.strip().splitlines()[0]
    if subject and subject.lower() not in first.lower():
        problems.append(f'the first line does not name {subject!r}; search reads that line first')
    tags = re.findall(r'#[\w\u0900-\u097F]+', desc)
    if len(tags) > HASHTAG_MAX:
        problems.append(f'{len(tags)} hashtags; use {HASHTAG_MAX} at most, over-tagging suppresses reach')
    bad = [t for t in tags if t.lower() in BANNED_HASHTAGS]
    if bad:
        problems.append(f'generic hashtags that change nothing: {", ".join(bad)}')
    return problems


def check_episode(episode: Path) -> int:
    """Validate every item in an episode's publish.json; returns the number of problems."""
    manifest = json.loads((episode / 'publish.json').read_text(encoding='utf-8'))
    bad = 0
    for item in manifest['items']:
        subject = item.get('subject') or ''
        for label, text, fn in (('title', item.get('title', ''), check_title),
                                ('description', item.get('description', ''), check_description)):
            problems = fn(text, subject)
            for pr in problems:
                print(f"  {item['key']:10s} {label:12s} {pr}")
                bad += 1
        # A review draft stays private until the owner has watched it, so it has no slot.
        if not item.get('publish_at') and not item.get('review_draft'):
            print(f"  {item['key']:10s} no publish_at; the item cannot be scheduled")
            bad += 1
    print(f"{episode.name}: {'OK' if not bad else str(bad) + ' problem(s)'}")
    return bad


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.split('\n\n')[0])
    ap.add_argument('--episode', required=True)
    args = ap.parse_args()
    ep = Path(args.episode)
    return 1 if check_episode(ep) else 0


if __name__ == '__main__':
    raise SystemExit(main())
