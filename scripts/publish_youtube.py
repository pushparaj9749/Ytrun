"""Manual, fail-closed YouTube publisher for the finished M87 renders.

Runs inside GitHub Actions where the OAuth client secrets and refresh token are
provided as environment variables. Stdlib only. Never prints tokens.

Flow per item: duplicate-title check against the channel's uploads -> resumable
upload (public) -> read back status -> optional thumbnail for the long video.
Any failure marks that item failed and continues with the next; quota exhaustion
stops remaining items. The workflow dispatch input must equal PUBLISH.
"""
import argparse
import json
from datetime import datetime, timezone
import mimetypes
import os
import re
import sys
import time
import urllib.error
import urllib.request
import uuid

API = 'https://www.googleapis.com/upload/youtube/v3'
REST = 'https://www.googleapis.com/youtube/v3'
TOKEN_URL = 'https://oauth2.googleapis.com/token'

LONG_TITLE = 'Black Hole Ki Pehli Tasveer: Andhare Ki Photo Kaise Li?'
LONG_DESC = (
    'Black hole se roshni bhi escape nahi kar sakti - phir uski image kaise bani? '
    'Is RAAZVERSE episode mein hum M87*, Event Horizon Telescope aur shadow vs event horizon '
    'ka farq samajhte hain: Earth-sized virtual telescope, 2017 ka data aur 2019 ki image, '
    'aur observation vs illustration.\n\n'
    'CREDITS\n'
    'M87* radio observation image: EHT Collaboration, CC BY 4.0, via ESO - '
    'https://www.eso.org/public/images/eso1907a/ (licence: https://www.eso.org/public/copyright/)\n'
    'Baaki visuals: is video ke liye banaye gaye AI-generated illustrations aur original '
    'conceptual animations hain; ye actual observations nahi hain. Narration: AI-generated voice.\n\n'
    'SOURCES\n'
    'EHT press release (2019): https://eventhorizontelescope.org/press-release-april-10-2019-astronomers-capture-first-image-black-hole\n'
    'ESO/EHT: https://www.eso.org/public/science/EHT-MilkyWay/\n'
    'NASA visualization: https://www.nasa.gov/universe/nasa-visualization-shows-a-black-holes-warped-world/\n'
    'NASA black hole FAQ: https://science.nasa.gov/solar-system/10-questions-you-might-have-about-black-holes/\n\n'
    '#BlackHole #M87 #EventHorizonTelescope #SpaceMystery #RAAZVERSE'
)
LONG_TAGS = ['black hole', 'M87', 'Event Horizon Telescope', 'space mystery',
             'science facts', 'Hinglish', 'RAAZVERSE', 'black hole in hindi',
             'black hole ki photo', 'space documentary']

SHORTS = [
    {
        'key': 'short-01',
        'path': 'production/01-m87-black-hole/final/short-01-FINAL-v2-1080x1920.mp4',
        'title': 'Black Hole Ki Photo Mein Asal Mein Kya Hai? #Shorts',
        'description': ('Black hole ki pehli tasveer mein jo kaala hissa hai, wo seedhe event horizon '
                        'ki boundary nahi hai! Shadow aur horizon ka farq samjho.\n\n'
                        'Visuals: AI-generated conceptual illustrations, actual observation nahi. '
                        'Narration: AI voice. Full video: {LONG_URL}\n\n'
                        '#BlackHole #Shorts #RAAZVERSE'),
        'tags': ['black hole', 'shadow', 'event horizon', 'shorts', 'RAAZVERSE', 'space facts'],
    },
    {
        'key': 'short-02',
        'path': 'production/01-m87-black-hole/final/short-02-FINAL-v2-1080x1920.mp4',
        'title': 'Dharti Kaise Bani Ek Telescope? #Shorts',
        'description': ('Scientists ne poori dharti jitna telescope banaya - lekin virtual! '
                        '8 radio facilities, precise timing, ek hi target: M87.\n\n'
                        'Visuals: AI-generated conceptual illustrations, actual observation nahi. '
                        'Narration: AI voice. Full video: {LONG_URL}\n\n'
                        '#EventHorizonTelescope #Shorts #RAAZVERSE'),
        'tags': ['Event Horizon Telescope', 'virtual telescope', 'shorts', 'RAAZVERSE', 'M87'],
    },
    {
        'key': 'short-03',
        'path': 'production/01-m87-black-hole/final/short-03-FINAL-v2-1080x1920.mp4',
        'title': 'Black Hole Ki Photo Kitni Purani Hai? #Shorts',
        'description': ('2019 mein release hui image ka data 2017 ka hai - aur radio waves ka safar '
                        'to lagbhag 55 million saal pehle shuru hua tha. Light-year time nahi, '
                        'doori ki ikai hai.\n\n'
                        'Visuals: AI-generated conceptual illustrations, actual observation nahi. '
                        'Narration: AI voice. Full video: {LONG_URL}\n\n'
                        '#BlackHole #Shorts #RAAZVERSE'),
        'tags': ['black hole', 'light years', 'M87', 'shorts', 'RAAZVERSE'],
    },
    {
        'key': 'short-04',
        'path': 'production/01-m87-black-hole/final/short-04-FINAL-v2-1080x1920.mp4',
        'title': 'Kya Ye Black Hole Ki Real Photo Hai? #Shorts',
        'description': ('Har shaandaar black hole image telescope ki photo nahi hoti - kuch '
                        'illustrations ya simulations hoti hain. Observation vs illustration '
                        'kaise pehchanein?\n\n'
                        'Visuals: AI-generated conceptual illustrations, actual observation nahi. '
                        'Narration: AI voice. Full video: {LONG_URL}\n\n'
                        '#BlackHole #Shorts #RAAZVERSE'),
        'tags': ['black hole', 'real or ai', 'illustration vs photo', 'shorts', 'RAAZVERSE'],
    },
]
LONG_ITEM = {
    'key': 'long',
    'path': 'production/01-m87-black-hole/final/m87-black-hole-FINAL-v2-1080p.mp4',
    'title': LONG_TITLE,
    'description': LONG_DESC,
    'tags': LONG_TAGS,
    'thumbnail': 'production/01-m87-black-hole/thumbnail.jpg',
}


OLD_IDS = ['6ZloiHIabGE', 'kBj5K7DgMi8', '8T9tnAH1FyY', 'Fz_UIYDB4go', 'LsgmO7eb2aA']


def retire_old(pub):
    """Delete superseded uploads; if the token cannot delete, hide them."""
    out = []
    for video_id in OLD_IDS:
        status, _, payload = _request('DELETE', REST + '/videos?id=' + video_id,
                                      headers=pub._auth())
        if status in (200, 204):
            out.append({'id': video_id, 'action': 'DELETED'})
            continue
        body = json.dumps({'id': video_id, 'status': {'privacyStatus': 'unlisted'}}).encode()
        status2, _, payload2 = _request(
            'PUT', REST + '/videos?part=status',
            body, dict(pub._auth(), **{'Content-Type': 'application/json'}))
        if status2 == 200:
            out.append({'id': video_id, 'action': 'UNLISTED', 'delete_http': status})
        else:
            out.append({'id': video_id, 'action': 'LEFT_PUBLIC',
                        'delete_http': status, 'unlist_http': status2})
    return out


# Text a generator must never leak into public metadata. A solo creator's pipeline once
# published titles ending in "Other options (YOUTUBE_RULES angles): ..."; these checks make
# that class of mistake fail closed here.
LEAK_PATTERNS = ('other options', 'youtuberules', 'youtube_rules', 'angles:', 'alternatives:',
                 'option 1', 'option 2', 'draft title', 'pipeline')


def check_metadata(title, description, tags):
    title = (title or '').strip()
    if not (3 <= len(title) <= 100):
        raise ValueError('Title must be 3-100 characters: ' + title)
    if title != ' '.join(title.split()):
        raise ValueError('Title has repeated or edge whitespace')
    if any(ch in title for ch in '<>'):
        raise ValueError('Title contains < or >')
    if re.search(r'\[[^\]]*\]', title):
        raise ValueError('Title contains bracketed text (alternatives?): ' + title)
    lowered = title.lower()
    for pat in LEAK_PATTERNS:
        if pat in lowered:
            raise ValueError(f'Title looks like leaked generator text ({pat!r}): ' + title)
    if len(description) > 5000:
        raise ValueError('Description too long')
    if sum(len(t) for t in tags) > 500:
        raise ValueError('Tags exceed 500 characters in total')
    if any(not t.strip() or len(t) > 30 for t in tags):
        raise ValueError('Tags must be 1-30 characters each')
    return title


def build_metadata(item, privacy='public', publish_at=None):
    """Metadata for one upload. `publish_at` schedules it (YouTube needs a private video)."""
    title = check_metadata(item['title'], item['description'], item.get('tags', []))
    description = item['description']
    return {
        'snippet': {
            'title': title,
            'description': description,
            'tags': item.get('tags', []),
            'categoryId': '28',
            'defaultLanguage': 'hi',
        },
        'status': _status(privacy, publish_at),
    }


def _status(privacy, publish_at=None):
    status = {
        'privacyStatus': privacy,
        'selfDeclaredMadeForKids': False,
        'embeddable': True,
        'publicStatsViewable': True,
        'license': 'youtube',
    }
    if not publish_at:
        return status
    dt = datetime.fromisoformat(str(publish_at))
    if dt.tzinfo is None:
        raise ValueError('publish_at must carry a timezone, e.g. 2026-12-09T16:00:00+05:30')
    if dt <= datetime.now(timezone.utc):
        raise ValueError(f'publish_at is in the past ({publish_at}); scheduling would publish now')
    # YouTube only schedules a private video: publishAt with any other status is rejected.
    status['privacyStatus'] = 'private'
    status['publishAt'] = dt.astimezone(timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ')
    return status


def is_duplicate(existing_titles, title):
    needle = ' '.join(title.lower().split())
    return any(' '.join(t.lower().split()) == needle for t in existing_titles)


def _request(method, url, data=None, headers=None, timeout=120):
    req = urllib.request.Request(url, data=data, method=method, headers=headers or {})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return r.status, dict(r.headers), r.read()
    except urllib.error.HTTPError as e:
        return e.code, dict(e.headers or {}), e.read()


class Publisher:
    def __init__(self, client_id, client_secret, refresh_token):
        if not (client_id and client_secret and refresh_token):
            raise RuntimeError('Missing YOUTUBE_CLIENT_ID / YOUTUBE_CLIENT_SECRET / YOUTUBE_REFRESH_TOKEN')
        body = json.dumps({
            'client_id': client_id, 'client_secret': client_secret,
            'refresh_token': refresh_token, 'grant_type': 'refresh_token',
        }).encode()
        status, _, payload = _request('POST', TOKEN_URL, body,
                                      {'Content-Type': 'application/json'})
        if status != 200:
            raise RuntimeError('Token refresh failed with HTTP %d' % status)
        self.token = json.loads(payload)['access_token']

    def _auth(self):
        return {'Authorization': 'Bearer ' + self.token}

    def scopes(self):
        try:
            status, _, payload = _request(
                'GET', 'https://oauth2.googleapis.com/tokeninfo?access_token=' + self.token)
            if status != 200:
                return []
            return json.loads(payload).get('scope', '').split()
        except OSError:
            return []

    def channel(self):
        """Best-effort identity lookup; token may hold upload-only scopes."""
        try:
            status, _, payload = _request(
                'GET', REST + '/channels?part=snippet,contentDetails&mine=true',
                headers=self._auth())
            if status != 200:
                print('WARN channels.list HTTP', status, '- identity check unavailable, continuing')
                return None, None
            items = json.loads(payload).get('items', [])
            if not items:
                print('WARN no channel returned - identity check unavailable, continuing')
                return None, None
            snippet = items[0]['snippet']
            return snippet['title'], items[0]['contentDetails']['relatedPlaylists']['uploads']
        except OSError as exc:
            print('WARN channels.list network error:', exc)
            return None, None

    def set_schedule(self, video_id: str, publish_at) -> tuple[int, str]:
        """Schedule an existing upload: it stays private until `publish_at`, then goes public.
        Returns (http status, payload). The upload-only token is usually refused here (403);
        the caller falls back to a scheduled re-upload."""
        dt_ = datetime.fromisoformat(str(publish_at))
        if dt_.tzinfo is None:
            raise ValueError('publish_at must carry a timezone')
        body = json.dumps({'id': video_id, 'status': {
            'privacyStatus': 'private',
            'publishAt': dt_.astimezone(timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ')}}).encode()
        status, _, payload = _request('PUT', REST + '/videos?part=status', body,
                                      dict(self._auth(), **{'Content-Type': 'application/json'}))
        return status, payload.decode('utf-8', 'replace')[:300]

    def existing_titles(self, uploads_playlist):
        """Best-effort duplicate scan; empty when identity/scope unavailable."""
        titles = []
        if not uploads_playlist:
            return titles
        try:
            url = (REST + '/playlistItems?part=snippet&maxResults=50&playlistId='
                   + uploads_playlist)
            status, _, payload = _request('GET', url, headers=self._auth())
            if status != 200:
                print('WARN playlistItems.list HTTP', status, '- duplicate scan unavailable')
                return titles
            for entry in json.loads(payload).get('items', []):
                titles.append(entry['snippet'].get('title', ''))
        except OSError as exc:
            print('WARN playlistItems network error:', exc)
        return titles

    def upload(self, item, privacy='public', publish_at=None):
        metadata = build_metadata(item, privacy, publish_at)
        path = item['path']
        size = os.path.getsize(path)
        init_url = API + '/videos?uploadType=resumable&part=snippet,status'
        status, headers, payload = _request(
            'POST', init_url, json.dumps(metadata).encode(),
            dict(self._auth(), **{'Content-Type': 'application/json; charset=UTF-8',
                                  'X-Upload-Content-Type': 'video/mp4',
                                  'X-Upload-Content-Length': str(size)}))
        if status != 200:
            raise RuntimeError('Upload session init failed HTTP %d: %s' % (status, payload[:300]))
        location = headers.get('Location') or headers.get('location')
        if not location:
            raise RuntimeError('No resumable session URL returned')
        with open(path, 'rb') as fh:
            blob = fh.read()
        last = b''
        for attempt in range(3):
            status, _, payload = _request(
                'PUT', location, blob,
                dict(self._auth(), **{'Content-Type': 'video/mp4',
                                      'Content-Length': str(size)}), timeout=1800)
            last = payload
            if status in (200, 201):
                resource = json.loads(payload)
                return resource['id']
            time.sleep(5 * (attempt + 1))
        raise RuntimeError('Video bytes upload failed: HTTP %d %s' % (status, last[:300]))

    def verify_public(self, video_id):
        status, _, payload = _request(
            'GET', REST + '/videos?part=status,snippet&id=' + video_id, headers=self._auth())
        if status != 200:
            return None
        items = json.loads(payload).get('items', [])
        return items[0]['status']['privacyStatus'] if items else None

    def set_thumbnail(self, video_id, path):
        boundary = 'raazverse-' + uuid.uuid4().hex
        with open(path, 'rb') as fh:
            blob = fh.read()
        body = (('--%s\r\nContent-Type: application/json; charset=UTF-8\r\n\r\n{}\r\n'
                 '--%s\r\nContent-Type: image/jpeg\r\n\r\n' % (boundary, boundary)).encode()
                + blob + ('\r\n--%s--\r\n' % boundary).encode())
        status, _, payload = _request(
            'POST', API + '/thumbnails/set?videoId=' + video_id, body,
            dict(self._auth(), **{'Content-Type': 'multipart/related; boundary=' + boundary}))
        return status in (200, 201)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--confirm', required=True)
    parser.add_argument('--items', default='all', choices=['all', 'long', 'shorts', 'none'])
    parser.add_argument('--privacy', default='public', choices=['public', 'unlisted', 'private'])
    parser.add_argument('--retire-old', action='store_true')
    args = parser.parse_args()
    if args.confirm != 'PUBLISH':
        print('Refusing to publish: confirm input was not PUBLISH (fail-closed).')
        return 2

    try:
        return _run(args)
    except Exception as exc:  # noqa: BLE001
        print('FINAL-STATUS FATAL', type(exc).__name__, str(exc)[:300], flush=True)
        return 1


def _run(args):
    pub = Publisher(os.environ.get('YOUTUBE_CLIENT_ID', ''),
                    os.environ.get('YOUTUBE_CLIENT_SECRET', ''),
                    os.environ.get('YOUTUBE_REFRESH_TOKEN', ''))
    granted = pub.scopes()
    print('Granted scopes:', ', '.join(granted) if granted else '(tokeninfo unavailable)')
    if granted and 'https://www.googleapis.com/auth/youtube.upload' not in granted:
        print('BLOCKER: token lacks youtube.upload scope; no upload attempted.')
        return 3
    title, uploads = pub.channel()
    print('Authorized channel:', title or '(unavailable - upload scope only)')
    existing = pub.existing_titles(uploads)
    print('Existing uploads checked for duplicates:', len(existing))

    plan = ([LONG_ITEM] if args.items in ('all', 'long') else []) + \
           (SHORTS if args.items in ('all', 'shorts') else [])
    results = []
    long_url = ''
    for item in plan:
        record = {'key': item['key'], 'title': item['title']}
        if is_duplicate(existing, item['title']):
            record.update(status='SKIPPED_DUPLICATE')
            results.append(record)
            print('RESULT', json.dumps(record))
            continue
        description = item['description']
        if '{LONG_URL}' in description:
            description = description.replace('{LONG_URL}', long_url or '(see channel)')
            item = dict(item, description=description)
        try:
            video_id = pub.upload(item, args.privacy)
            privacy = pub.verify_public(video_id)
            record.update(video_id=video_id, privacy=privacy,
                          url='https://youtu.be/' + video_id,
                          status='UPLOADED' if privacy == args.privacy else 'UPLOADED_UNVERIFIED')
            if item.get('thumbnail'):
                record['thumbnail'] = 'OK' if pub.set_thumbnail(video_id, item['thumbnail']) else 'FAILED'
            if item['key'] == 'long':
                long_url = record['url']
        except Exception as exc:  # noqa: BLE001 - per-item isolation, reported below
            record.update(status='FAILED', error=str(exc)[:500])
            if 'quota' in str(exc).lower():
                results.append(record)
                print('RESULT', json.dumps(record))
                break
        results.append(record)
        print('RESULT', json.dumps(record), flush=True)

    summary_path = os.environ.get('GITHUB_STEP_SUMMARY')
    if summary_path:
        with open(summary_path, 'a', encoding='utf-8') as fh:
            fh.write('## Publication results\n')
            for record in results:
                line = '- **%s** (%s): %s' % (record['key'], record['status'], record.get('error', ''))
                if record.get('url'):
                    line += ' ' + record['url']
                fh.write(line + '\n')
    ok = any(r['status'].startswith('UPLOADED') for r in results)
    if args.retire_old and (ok or args.items == 'none'):
        for record in retire_old(pub):
            print('OLD-RESULT', json.dumps(record), flush=True)
            results.append({'key': 'old:' + record['id'], 'status': record['action'],
                            'video_id': record['id']})
    retired_clean = all(r['status'] != 'LEFT_PUBLIC' for r in results if r['key'].startswith('old:'))
    good = ok or (args.items == 'none' and retired_clean and any(r['key'].startswith('old:') for r in results))
    print('FINAL-STATUS', 'OK' if good else 'NO-UPLOADS', json.dumps(results), flush=True)
    return 0 if good else 1


if __name__ == '__main__':
    sys.exit(main())
