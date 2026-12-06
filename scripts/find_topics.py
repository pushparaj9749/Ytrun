#!/usr/bin/env python3
"""Daily outlier scan for the RAAZVERSE niche: what is working right now.

Katran-style idea discovery without Katran. For every query in brand/topics.json the
script searches recent YouTube videos, then compares each video's views with the median
views of its OWN channel's recent uploads (the candidate itself excluded). A video that
did 4x its channel's normal is an outlier whatever the channel size; a mega-channel's
average upload is not. Results are ranked by ratio and written to
production/topic-briefs/<date>.{json,md} plus latest.{json,md}.

Stdlib only. The only network endpoints are googleapis.com. Credentials come from the
environment and are never printed:
  * YOUTUBE_API_KEY (Data API key), or
  * YOUTUBE_CLIENT_ID / YOUTUBE_CLIENT_SECRET / YOUTUBE_REFRESH_TOKEN (the publisher's
    OAuth refresh token, exchanged for an access token in-process).
Quota is counted on every call: search.list = 100 units, everything else = 1. The run
refuses to go past quota_budget_units.

When no API credential can read public data (the publisher's OAuth token is upload-only,
so search.list answers 403), the same scan runs against YouTube's public results and
channel pages instead: approximate counts as displayed ("1.2M views"), the same ratio
logic. The report records which source produced it. The API path is the accurate one;
a free Data API key in the YOUTUBE_API_KEY secret switches it on.
"""
from __future__ import annotations

import argparse
import datetime as dt
import json
import os
import re
import statistics
import sys
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

REST = 'https://www.googleapis.com/youtube/v3'
TOKEN_URL = 'https://oauth2.googleapis.com/token'
SEARCH_UNITS = 100
ROOT = Path(__file__).resolve().parent.parent


class ApiError(RuntimeError):
    def __init__(self, status, message):
        super().__init__(f'YouTube API HTTP {status}: {message[:300]}')
        self.status = status


def http_json(method, url, data=None, headers=None, timeout=60):
    req = urllib.request.Request(url, data=data, method=method, headers=headers or {})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return json.loads(r.read())
    except urllib.error.HTTPError as exc:
        raise ApiError(exc.code, exc.read().decode('utf-8', 'replace')) from None


class YouTube:
    """API key or OAuth bearer, with a running quota tally and a hard budget."""

    def __init__(self, api_key=None, client_id=None, client_secret=None,
                 refresh_token=None, budget=6000, fetch=http_json):
        self.fetch = fetch
        self.budget = int(budget)
        self.used = 0
        self.calls = 0
        self._key = api_key
        self._headers = {}
        if not api_key and client_id and client_secret and refresh_token:
            body = json.dumps({'client_id': client_id, 'client_secret': client_secret,
                               'refresh_token': refresh_token,
                               'grant_type': 'refresh_token'}).encode()
            tok = fetch('POST', TOKEN_URL, body, {'Content-Type': 'application/json'})
            self._headers = {'Authorization': 'Bearer ' + tok['access_token']}
        if not api_key and not self._headers:
            raise RuntimeError('No YouTube credentials: set YOUTUBE_API_KEY, or the '
                               'YOUTUBE_CLIENT_ID / YOUTUBE_CLIENT_SECRET / '
                               'YOUTUBE_REFRESH_TOKEN trio')

    @classmethod
    def from_env(cls, budget):
        return cls(api_key=os.environ.get('YOUTUBE_API_KEY') or None,
                   client_id=os.environ.get('YOUTUBE_CLIENT_ID'),
                   client_secret=os.environ.get('YOUTUBE_CLIENT_SECRET'),
                   refresh_token=os.environ.get('YOUTUBE_REFRESH_TOKEN'),
                   budget=budget)

    def get(self, path, params, units=1):
        if self.used + units > self.budget:
            raise RuntimeError(f'quota budget exhausted: used {self.used}, need {units} '
                               f'more, budget {self.budget} units')
        q = dict(params)
        if self._key:
            q['key'] = self._key
        self.used += units
        self.calls += 1
        return self.fetch('GET', REST + path + '?' + urllib.parse.urlencode(q),
                          headers=self._headers)


# ------------------------------------------------------------------ pure helpers
def parse_duration(value):
    """ISO 8601 period (PT1M2S) to seconds, or None."""
    m = re.fullmatch(r'P(?:(\d+)D)?(?:T(?:(\d+)H)?(?:(\d+)M)?(?:(\d+)S)?)?', value or '')
    if not m or value == 'P':
        return None
    d, h, mi, s = (int(x) if x else 0 for x in m.groups())
    return d * 86400 + h * 3600 + mi * 60 + s


def median_views(values):
    values = [v for v in values if v is not None]
    return statistics.median(values) if values else None


def ratio(views, channel_median):
    if not views or not channel_median:
        return None
    return round(views / channel_median, 2)


def channel_judgeable(normal, cfg):
    """A channel whose recent uploads get almost no views has no 'normal' to beat."""
    return normal is not None and normal['median'] >= float(cfg.get('channel_median_min', 100))


def excluded_reason(candidate, cfg):
    """Why a candidate cannot be an outlier for us, or None."""
    text = (candidate.get('title') or '').lower()
    for term in cfg.get('exclude_terms', []):
        if term.lower() in text:
            return f'excluded term: {term}'
    if candidate.get('views') is None:
        return 'no view count'
    if candidate['views'] < int(cfg.get('views_min', 0)):
        return 'below views_min'
    dur = candidate.get('duration_s')
    if dur is not None and dur > int(cfg.get('max_duration_s', 10 ** 9)):
        return 'longer than max_duration_s'
    return None


def brand_fit(candidate, cfg):
    text = (candidate.get('title') or '').lower()
    return any(t.lower() in text for t in cfg.get('brand_fit_terms', []))


def age_days(published_at, now):
    try:
        then = dt.datetime.fromisoformat(published_at.replace('Z', '+00:00'))
    except (AttributeError, ValueError):
        return None
    return max(0.0, (now - then).total_seconds() / 86400.0)


# ------------------------------------------------------------------ API steps
def search_query(yt, query, cfg, published_after):
    """One search.list call (100 units) -> candidate dicts, deduplicated by caller."""
    params = {'part': 'snippet', 'q': query['q'], 'type': 'video', 'maxResults': 25,
              'order': 'viewCount', 'publishedAfter': published_after,
              'regionCode': cfg.get('region', 'IN'),
              'relevanceLanguage': cfg.get('language', 'hi'), 'safeSearch': 'none'}
    if query.get('kind') == 'short':
        params['videoDuration'] = 'short'
    data = yt.get('/search', params, SEARCH_UNITS)
    out = []
    for item in data.get('items', []):
        vid = (item.get('id') or {}).get('videoId')
        snip = item.get('snippet') or {}
        if not vid:
            continue
        out.append({'id': vid, 'title': snip.get('title', ''),
                    'channel_id': snip.get('channelId', ''),
                    'channel_title': snip.get('channelTitle', ''),
                    'published_at': snip.get('publishedAt', ''),
                    'query': query['q']})
    return out


def add_statistics(yt, candidates):
    """videos.list in batches of 50: views, likes, duration."""
    ids = [c['id'] for c in candidates]
    for i in range(0, len(ids), 50):
        data = yt.get('/videos', {'part': 'statistics,contentDetails',
                                  'id': ','.join(ids[i:i + 50])})
        by_id = {it['id']: it for it in data.get('items', [])}
        for c in candidates[i:i + 50]:
            it = by_id.get(c['id'])
            if not it:
                continue
            st = it.get('statistics') or {}
            vc = st.get('viewCount')
            c['views'] = int(vc) if vc is not None else None
            c['likes'] = int(st.get('likeCount') or 0)
            c['duration_s'] = parse_duration((it.get('contentDetails') or {}).get('duration'))
            c['definition'] = (it.get('contentDetails') or {}).get('definition')


def channel_normal(yt, channel_id, cfg, exclude=frozenset()):
    """The channel's own normal: median views over its recent uploads.

    channels.list -> uploads playlist -> playlistItems.list (recent_n) -> videos.list.
    Returns None when the channel is too new to judge (fewer than 3 videos with counts).
    """
    data = yt.get('/channels', {'part': 'statistics,contentDetails', 'id': channel_id})
    items = data.get('items', [])
    if not items:
        return None
    st = items[0].get('statistics') or {}
    uploads = ((items[0].get('contentDetails') or {}).get('relatedPlaylists') or {}).get('uploads')
    if not uploads:
        return None
    pl = yt.get('/playlistItems', {'part': 'contentDetails', 'maxResults': min(50, int(cfg.get('channel_recent_n', 50))),
                                   'playlistId': uploads})
    vids = [it['contentDetails']['videoId'] for it in pl.get('items', [])
            if it.get('contentDetails', {}).get('videoId') not in exclude]
    views = []
    for i in range(0, len(vids), 50):
        vs = yt.get('/videos', {'part': 'statistics', 'id': ','.join(vids[i:i + 50])})
        for it in vs.get('items', []):
            vc = (it.get('statistics') or {}).get('viewCount')
            if vc is not None:
                views.append(int(vc))
    if len(views) < 3:
        return None
    return {'median': statistics.median(views), 'n': len(views),
            'subscribers': int(st.get('subscriberCount') or 0),
            'max': max(views)}


def estimate_units(cfg, n_queries):
    """Upper bound on quota for a run with this config."""
    channels = min(int(cfg.get('max_channels', 40)), 25 * n_queries)
    per_channel = 2 + (int(cfg.get('channel_recent_n', 50)) + 49) // 50
    return n_queries * SEARCH_UNITS + n_queries * per_channel + channels * per_channel


# ------------------------------------------------------------------ page source (no API key)
UA = ('Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) '
      'Chrome/124.0 Safari/537.36')


def parse_view_text(text):
    """'1,234,567 views' / '1.2M views' / '12K views' / 'No views' -> int or None."""
    if not text:
        return None
    m = re.search(r'([\d.,]+)\s*([KMB])?', text, re.I)
    if not m:
        return None
    try:
        value = float(m.group(1).replace(',', ''))
    except ValueError:
        return None
    mult = {'k': 1e3, 'm': 1e6, 'b': 1e9}.get((m.group(2) or '').lower(), 1)
    return int(value * mult)


def parse_age_text(text):
    """'3 days ago' / '2 weeks ago' / '1 month ago' / '5 hours ago' -> days or None."""
    if not text:
        return None
    m = re.search(r'(\d+)\s+(second|minute|hour|day|week|month|year)s?\s+ago', text, re.I)
    if not m:
        return None
    n, unit = int(m.group(1)), m.group(2).lower()
    return {'second': 1 / 86400, 'minute': 1 / 1440, 'hour': 1 / 24, 'day': 1,
            'week': 7, 'month': 30, 'year': 365}[unit] * n


def parse_clock(text):
    """'0:45' / '1:02:03' -> seconds or None."""
    if not text or not re.fullmatch(r'[\d:]+', text):
        return None
    secs = 0
    for part in text.split(':'):
        secs = secs * 60 + int(part)
    return secs


def initial_data(html, debug=None):
    """The ytInitialData JSON object embedded in a YouTube page, or None."""
    m = re.search(r'ytInitialData\s*=\s*({.+?})\s*;\s*</script>', html, re.S)
    if not m:
        m = re.search(r'ytInitialData\s*=\s*({.+?});(?:var\s|</script>)', html, re.S)
    if not m:
        if debug is not None:
            at = html.find('ytInitialData')
            debug.update({'len': len(html), 'has_key': at >= 0,
                          'snippet': html[at:at + 160] if at >= 0 else html[:160]})
        return None
    try:
        return json.loads(m.group(1))
    except ValueError:
        if debug is not None:
            debug.update({'len': len(html), 'json': 'invalid', 'tail': m.group(1)[-120:]})
        return None


def _walk(node, key):
    """Yield every dict value stored under `key` anywhere in a nested JSON tree."""
    if isinstance(node, dict):
        for k, v in node.items():
            if k == key and isinstance(v, dict):
                yield v
            yield from _walk(v, key)
    elif isinstance(node, list):
        for v in node:
            yield from _walk(v, key)


def _text(node, *path):
    """Dig into ytInitialData text nodes; returns the first plain string found."""
    cur = node
    for p in path:
        if not isinstance(cur, dict) or p not in cur:
            return ''
        cur = cur[p]
    if isinstance(cur, dict):
        if 'simpleText' in cur:
            return str(cur['simpleText'])
        if 'content' in cur and isinstance(cur['content'], str):   # viewModel text nodes
            return cur['content']
        if 'runs' in cur and cur['runs']:
            return str(cur['runs'][0].get('text', ''))
        return ''
    return str(cur or '')


def parse_search_page(html, debug=None):
    """videoRenderer entries of a results page -> candidate dicts with counts.

    When `debug` is a list, the first raw renderer (truncated) and the parse tally are
    appended to it, so a run that keeps nothing still shows why in its committed log.
    """
    data = initial_data(html)
    if data is None:
        return None
    out = []
    renderers = [vr for vr in _walk(data, 'videoRenderer') if vr.get('videoId')]
    entry = {'renderers': len(renderers)}
    if debug is not None:
        debug.append(entry)
    for vr in renderers:
        vid = vr.get('videoId')
        runs = (vr.get('ownerText') or {}).get('runs') or [{}]
        browse = ((runs[0].get('navigationEndpoint') or {}).get('browseEndpoint')) or {}
        title = _text(vr, 'title') or _text(vr, 'headline')
        age = parse_age_text(_text(vr, 'publishedTimeText'))
        if age is None:   # older layouts keep "3 weeks ago" inside videoInfo runs
            for run in (vr.get('videoInfo') or {}).get('runs') or []:
                age = parse_age_text(run.get('text'))
                if age is not None:
                    break
        if 'keys' not in entry:
            entry['keys'] = sorted(vr.keys())[:40]
        out.append({'id': vid, 'title': title.strip(),
                    'channel_id': browse.get('browseId', ''),
                    'channel_title': _text(vr, 'ownerText') or _text(vr, 'longBylineText'),
                    'views': parse_view_text(_text(vr, 'viewCountText')),
                    'age_days': age,
                    'duration_s': parse_clock(_text(vr, 'lengthText')),
                    'published_at': '', 'likes': None, 'definition': None})
    return out


def parse_channel_page(html, debug=None):
    """richItemRenderer entries of a channel /videos tab -> [(video_id, views, age_days)].

    Newer channel tabs render some items as lockupViewModel; those carry the view text in
    metadata rows, which the second pass below reads.
    """
    data = initial_data(html, debug)
    if data is None:
        return None
    out = []
    kinds = {}
    for item in _walk(data, 'richItemRenderer'):
        content = item.get('content') or {}
        kind = next(iter(content), '')
        kinds[kind] = kinds.get(kind, 0) + 1
        if kind == 'videoRenderer':
            vr = content['videoRenderer']
            out.append((vr.get('videoId'), parse_view_text(_text(vr, 'viewCountText')),
                        parse_age_text(_text(vr, 'publishedTimeText'))))
        elif kind == 'lockupViewModel':
            out.append(parse_lockup(content['lockupViewModel']))
    if debug is not None:
        debug.update({'kinds': kinds, 'rows': len(out),
                      'with_views': sum(1 for r in out if r[1] is not None)})
    return out


def _strings(node):
    """Every plain string inside a nested JSON tree, in document order."""
    if isinstance(node, dict):
        for k, v in node.items():
            if k in ('simpleText', 'text', 'content') and isinstance(v, str):
                yield v
            else:
                yield from _strings(v)
    elif isinstance(node, list):
        for v in node:
            yield from _strings(v)


def parse_lockup(lv):
    """Channel-tab lockupViewModel -> (video_id, views, age_days).

    metadata.lockupMetadataViewModel.metadata.contentMetadataViewModel.metadataRows[0]
    .metadataParts = [{"text": {"content": "60K"}, "accessibilityLabel": "60K views",
    "leadingIcon": {"name": "PLAY_ARROW_OUTLINED"}}, {"text": {"content": "1 day ago"}}]
    """
    views = age = None
    for rows in _walk_lists(lv, 'metadataRows'):
        for row in rows:
            if not isinstance(row, dict):
                continue
            for part in row.get('metadataParts') or []:
                txt = _text(part, 'text')
                label = str(part.get('accessibilityLabel') or '')
                icon = str((part.get('leadingIcon') or {}).get('name') or '')
                if 'view' in label.lower() or icon == 'PLAY_ARROW_OUTLINED':
                    views = parse_view_text(txt)
                elif 'ago' in txt.lower() or 'ago' in label.lower():
                    age = parse_age_text(txt or label)
        if views is not None:
            break
    vid = lv.get('contentId') or ''
    if not vid:   # some layouts: the id is only in the thumbnail URL
        m = re.search(r'/vi/([A-Za-z0-9_-]{11})/', json.dumps(lv))
        vid = m.group(1) if m else ''
    return vid, views, age


def _walk_lists(node, key):
    """Yield every list value stored under `key` anywhere in a nested JSON tree."""
    if isinstance(node, dict):
        for k, v in node.items():
            if k == key and isinstance(v, list):
                yield v
            yield from _walk_lists(v, key)
    elif isinstance(node, list):
        for v in node:
            yield from _walk_lists(v, key)


def _fetch_text(method, url, data=None, headers=None, timeout=60):
    req = urllib.request.Request(url, data=data, method=method, headers=headers or {})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return r.read().decode('utf-8', 'replace')


class PageSource:
    """The same scan without an API key: YouTube's public results and channel pages.

    Counts are as displayed (rounded), ages as displayed ('3 days ago'). Good enough to
    rank outliers; the report says `source: page` so nobody mistakes it for exact data.
    """
    name = 'page'
    used = 0
    budget = 0

    def __init__(self, fetch=None):
        self.fetch = fetch or _fetch_text
        self.calls = 0
        self.debug = []

    def _get(self, url):
        self.calls += 1
        return self.fetch('GET', url, headers={'User-Agent': UA,
                                               'Accept-Language': 'en-IN,en;q=0.9',
                                               'Cookie': 'CONSENT=YES+cb; SOCS=CAI'})

    def search(self, query, cfg, since):
        # search filter tokens: Shorts only / uploaded this month (YouTube ignores unknown tokens,
        # so the lookback is applied again below rather than trusted to the token)
        sp = 'EgIYAQ%3D%3D' if query.get('kind') == 'short' else 'EgIIBA%3D%3D'   # Shorts / this month
        url = ('https://www.youtube.com/results?search_query=' + urllib.parse.quote(query['q'])
               + '&sp=' + sp + '&gl=' + cfg.get('region', 'IN') + '&hl=en')
        found = parse_search_page(self._get(url), self.debug)
        if found is None:
            raise RuntimeError('results page had no ytInitialData for ' + query['q'])
        if found:
            self.debug[-1]['query'] = query['q']
            self.debug[-1]['with_views'] = sum(1 for c in found if c.get('views') is not None)
        now = dt.datetime.now(dt.timezone.utc)
        lookback = float(cfg.get('lookback_days', 7))
        kept = []
        for c in found:
            c['query'] = query['q']
            if c['age_days'] is not None:
                if c['age_days'] > lookback * 1.15:
                    continue
                c['published_at'] = (now - dt.timedelta(days=c['age_days'])).strftime('%Y-%m-%dT%H:%M:%SZ')
            kept.append(c)
        return kept

    def stats(self, cands):
        return None   # counts and lengths already came from the results page

    def channel_normal(self, channel_id, cfg, exclude=frozenset()):
        dbg = {'channel': channel_id}
        url = f'https://www.youtube.com/channel/{channel_id}/videos?hl=en'
        rows = parse_channel_page(self._get(url), dbg)
        self.channel_debug = (getattr(self, 'channel_debug', []) + [dbg])[-5:]
        if rows is not None and len([v for _, v, _ in rows if v is not None]) < 3:
            self.channel_debug[-1]['note'] = 'fewer than 3 items with view counts'
        if rows is None:
            return None
        views = [v for vid, v, _ in rows if vid not in exclude and v is not None]
        if len(views) < 3:
            return None
        return {'median': statistics.median(views), 'n': len(views),
                'subscribers': 0, 'max': max(views)}


class ApiSource:
    """The Data API behind the same interface as PageSource."""
    name = 'api'

    def __init__(self, yt):
        self.yt = yt

    used = property(lambda self: self.yt.used)
    calls = property(lambda self: self.yt.calls)
    budget = property(lambda self: self.yt.budget)

    def search(self, query, cfg, since):
        return search_query(self.yt, query, cfg, since)

    def stats(self, cands):
        return add_statistics(self.yt, cands)

    def channel_normal(self, channel_id, cfg, exclude=frozenset()):
        return channel_normal(self.yt, channel_id, cfg, exclude)


def make_source(budget):
    """API key or OAuth token when it can read; otherwise the public pages."""
    try:
        yt = YouTube.from_env(budget)
    except RuntimeError:
        return PageSource(), 'no YouTube API credentials; used public pages'
    if yt._key:   # an API key reads public data without any scope question
        return ApiSource(yt), None
    try:          # the publisher's token may be upload-only: probe one cheap read first
        yt.get('/videos', {'part': 'statistics', 'id': 'dQw4w9WgXcQ', 'maxResults': 1})
        return ApiSource(yt), None
    except (ApiError, RuntimeError, OSError) as exc:
        return PageSource(), f'API read unavailable ({str(exc)[:90]}); used public pages'


# ------------------------------------------------------------------ scan
def scan(cfg, source, now, queries=None):
    """Run the whole scan. Returns the result dict (also the JSON output)."""
    queries = queries or cfg['queries']
    since = (now - dt.timedelta(days=int(cfg.get('lookback_days', 7)))).strftime('%Y-%m-%dT%H:%M:%SZ')
    errors, candidates = [], {}

    def guard(fn, *args, **kw):
        try:
            return fn(*args, **kw)
        except RuntimeError as exc:
            if str(exc).startswith('quota budget exhausted'):
                raise            # a half scan would read as "no outliers"; fail instead
            errors.append(f'{type(exc).__name__}: {str(exc)[:300]}')
            return None
        except (ApiError, OSError) as exc:
            errors.append(f'{type(exc).__name__}: {str(exc)[:300]}')
            return None

    for q in queries:
        found = guard(source.search, q, cfg, since)
        for c in found or []:
            candidates.setdefault(c['id'], c)
    if not candidates:
        hint = ''
        if errors and all(e.startswith('YouTube API HTTP 403') for e in errors):
            hint = ('\n  hint: 403 on search.list usually means the OAuth token is upload-only. '
                    'Add a free YouTube Data API v3 key as the YOUTUBE_API_KEY secret, or '
                    're-authorise the refresh token with the youtube.readonly scope.')
        raise RuntimeError('no candidates: every search failed or returned nothing\n  '
                           + '\n  '.join(errors) + hint)

    cands = list(candidates.values())
    guard(source.stats, cands)

    kept, skipped = [], {}
    for c in cands:
        reason = excluded_reason(c, cfg)
        if reason:
            skipped[c['id']] = reason
        else:
            kept.append(c)

    channel_ids, seen = [], set()
    for c in sorted(kept, key=lambda k: -(k.get('views') or 0)):
        cid = c['channel_id']
        if cid and cid not in seen:
            seen.add(cid)
            channel_ids.append(cid)
    channel_ids = channel_ids[:int(cfg.get('max_channels', 40))]
    exclude = frozenset(c['id'] for c in kept)
    channels = {}
    for cid in channel_ids:
        normal = guard(source.channel_normal, cid, cfg, exclude)
        if normal:
            channels[cid] = normal

    results = []
    for c in kept:
        normal = channels.get(c['channel_id'])
        if not channel_judgeable(normal, cfg):
            skipped[c['id']] = 'channel too small to judge' if normal else 'channel not measured'
            continue
        r = ratio(c.get('views'), normal['median'])
        if r is None or r < float(cfg.get('ratio_min', 3)):
            skipped[c['id']] = f'below ratio_min ({r}x)'
            continue
        age = age_days(c.get('published_at', ''), now)
        results.append({**c, 'ratio': r, 'channel_median': normal['median'],
                        'channel_subscribers': normal['subscribers'],
                        'channel_recent_n': normal['n'], 'age_days': round(age, 1) if age is not None else None,
                        'views_per_day': int(c['views'] / max(1.0, age or 1.0)),
                        'brand_fit': brand_fit(c, cfg),
                        'url': 'https://youtu.be/' + c['id']})
    # rank: brand fit first, then the ratio capped at 100 (a 2-view channel's 172577x is noise,
    # not a 1000x better idea than a 50x), then raw views
    results.sort(key=lambda r: (not r['brand_fit'], -min(r['ratio'], 100.0), -(r['views'] or 0)))

    return {'generated_at': now.strftime('%Y-%m-%dT%H:%M:%SZ'), 'date': now.strftime('%Y-%m-%d'),
            'source': source.name,
            'config': {k: v for k, v in cfg.items() if k not in ('note', 'queries', 'exclude_terms', 'brand_fit_terms')},
            'queries': [q['q'] for q in queries],
            'quota': {'used_units': getattr(source, 'used', 0), 'calls': getattr(source, 'calls', 0),
                      'budget_units': getattr(source, 'budget', 0)},
            'errors': errors, 'candidates_seen': len(cands), 'candidates_kept': len(kept),
            'skipped': skipped, 'debug': getattr(source, 'debug', [])[:3],
            'channel_debug': getattr(source, 'channel_debug', []),
            'channels_measured': len(channels), 'outliers': results}


# ------------------------------------------------------------------ output
def _cell(text):
    return re.sub(r'[\[\]|]', ' ', str(text)).strip()


def render_markdown(result, cfg):
    lines = [f"# Topic brief — {result['date']}", '',
             f"Generated {result['generated_at']}. Videos from the last {cfg.get('lookback_days', 7)} days "
             f"doing at least {cfg.get('ratio_min')}x their own channel's median views "
             f"(channel median over recent uploads, candidate excluded). Ranked by ratio (capped at 100x so a "
             f"two-view channel's number cannot outrank a real 50x), then views; brand-fit rows first.", '',
             f"Candidates seen {result['candidates_seen']}, kept after filters {result['candidates_kept']}, "
             f"channels measured {result['channels_measured']}, outliers {len(result['outliers'])}. "
             + (f"Quota {result['quota']['used_units']} units in {result['quota']['calls']} calls "
                f"(budget {result['quota']['budget_units']})." if result.get('source') == 'api'
                else f"Source: YouTube public pages, {result['quota']['calls']} requests; counts are as "
                     f"displayed (rounded), not exact."), '']
    if result['errors']:
        lines += ['## API errors', ''] + [f'- {e}' for e in result['errors']] + ['']
    if not result['outliers'] and result.get('skipped'):
        reasons = {}
        for why in result['skipped'].values():
            key = why.split(' (')[0]
            reasons[key] = reasons.get(key, 0) + 1
        lines += ['## Why nothing passed', '',
                  ', '.join(f'{k}: {v}' for k, v in sorted(reasons.items(), key=lambda kv: -kv[1])), '']
    lines += ['How to use: read `brand/raazverse.md` first. Pick one row that passes the topic '
              'filters, check the channel has no upload on it yet, then start `research.md` with '
              'the row copied at the top. Copy the topic and the shape, never the footage.', '',
              '| # | Fit | Ratio | Views | Ch. median | Age d | Len s | Channel (subs) | Title | Query |',
              '|---|---|---|---|---|---|---|---|---|---|']
    for i, r in enumerate(result['outliers'], 1):
        lines.append(f"| {i} | {'yes' if r['brand_fit'] else '-'} | {r['ratio']:.1f}x | {r['views']:,} | "
                     f"{int(r['channel_median']):,} | {r['age_days']} | {r.get('duration_s') or '-'} | "
                     f"{_cell(r['channel_title'])} ({r['channel_subscribers']:,}) | "
                     f"[{_cell(r['title'])}]({r['url']}) | {r['query']} |")
    if not result['outliers']:
        lines.append('| - | - | - | - | - | - | - | - | no outlier passed the filters | - |')
    lines += ['', 'Queries: ' + ', '.join(f'`{q}`' for q in result['queries']), '']
    return '\n'.join(lines)


def write_outputs(result, cfg, out_dir):
    out_dir.mkdir(parents=True, exist_ok=True)
    md = render_markdown(result, cfg)
    js = json.dumps(result, indent=1, ensure_ascii=False)
    (out_dir / f"{result['date']}.md").write_text(md, encoding='utf-8')
    (out_dir / f"{result['date']}.json").write_text(js, encoding='utf-8')
    (out_dir / 'latest.md').write_text(md, encoding='utf-8')
    (out_dir / 'latest.json').write_text(js, encoding='utf-8')
    return out_dir / 'latest.md'


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split('\n', 1)[0])
    ap.add_argument('--config', default=str(ROOT / 'brand' / 'topics.json'))
    ap.add_argument('--out-dir', default=str(ROOT / 'production' / 'topic-briefs'))
    ap.add_argument('--query', action='append', help='run only this query (repeatable)')
    ap.add_argument('--budget', type=int, help='override quota_budget_units')
    args = ap.parse_args(argv)

    cfg = json.loads(Path(args.config).read_text(encoding='utf-8'))
    if args.budget:
        cfg['quota_budget_units'] = args.budget
    queries = cfg['queries']
    if args.query:
        queries = [{'q': q, 'kind': 'any'} for q in args.query]
    need = estimate_units(cfg, len(queries))
    if need > int(cfg['quota_budget_units']):
        raise SystemExit(f'need about {need} units for {len(queries)} queries, budget is '
                         f'{cfg["quota_budget_units"]}: pass --budget or fewer queries')

    source, note = make_source(cfg['quota_budget_units'])
    if note:
        print(note)
    now = dt.datetime.now(dt.timezone.utc)
    result = scan(cfg, source, now, queries)
    path = write_outputs(result, cfg, Path(args.out_dir))
    print(f'source {source.name}; {result["quota"]["calls"]} requests, '
          f'{result["quota"]["used_units"]} quota units; '
          f'{result["candidates_seen"]} candidates, {result["candidates_kept"]} kept, '
          f'{len(result["outliers"])} outliers -> {path}')
    for r in result['outliers'][:12]:
        print(f"  {r['ratio']:5.1f}x  {r['views']:>10,} views  {r['channel_title'][:28]:28}  "
              f"{r['title'][:70]}")
    for e in result['errors']:
        print('  WARN', e)
    if not result['outliers']:
        for d in result.get('channel_debug', [])[:5]:
            print('  CHANNEL', json.dumps(d, ensure_ascii=False)[:300])
    return 0


if __name__ == '__main__':
    sys.exit(main())
