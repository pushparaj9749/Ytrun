"""Manual, fail-closed YouTube publisher driven by a manifest (any episode, any item list).

    python scripts/publish_items.py --manifest production/<ep>/publish.json \
        --confirm PUBLISH --privacy private

The manifest names each render to upload with its title, description, tags and optional
thumbnail. Gates, in order (any failure stops everything before a single byte is sent):

  * the dispatch input must equal PUBLISH and AUTO_PUBLISH must be falsy;
  * every file named in the manifest must exist;
  * every item must pass publish_youtube.check_metadata (title 3-100 chars, no leaked
    generator text, description <= 5000, tags <= 500 chars in total);
  * no title may duplicate an earlier upload: checked against the channel's upload list
    when the token can read it, and always against the local registry
    production/publish-results/published.json, which every successful run appends to.

Uploads use the OAuth helpers in publish_youtube.py; secrets arrive through the
environment and are never printed. Results are printed as RESULT json lines and written
to the path in PUBLISH_RESULTS (json) for the workflow to commit.
"""
from __future__ import annotations

import argparse
import datetime as dt
import json
import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from publish_youtube import Publisher, build_metadata, is_duplicate  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
REGISTRY = ROOT / 'production' / 'publish-results' / 'published.json'


def load_registry() -> list:
    if REGISTRY.exists():
        return json.loads(REGISTRY.read_text(encoding='utf-8')).get('items', [])
    return []


def validate(manifest: dict, registry: list, existing_titles: list, skip_duplicates=False) -> list:
    items = manifest.get('items') or []
    if not items:
        raise ValueError('manifest has no items')
    seen = set()
    for it in items:
        for field in ('key', 'path', 'title', 'description'):
            if not it.get(field):
                raise ValueError(f"item {it.get('key')} is missing {field}")
        path = (ROOT / it['path']) if not Path(it['path']).is_absolute() else Path(it['path'])
        if not path.exists():
            raise FileNotFoundError(f"item {it['key']}: render not found: {it['path']}")
        if it.get('thumbnail') and not (ROOT / it['thumbnail']).exists():
            raise FileNotFoundError(f"item {it['key']}: thumbnail not found: {it['thumbnail']}")
        build_metadata(dict(it, path=str(path)), 'private')        # metadata hygiene, fail closed
        title = ' '.join(it['title'].split()).lower()
        if title in seen:
            raise ValueError(f"item {it['key']}: duplicate title inside the manifest")
        seen.add(title)
        if not skip_duplicates and (is_duplicate([r['title'] for r in registry], it['title']) or
                                    is_duplicate(existing_titles, it['title'])):
            raise ValueError(f"item {it['key']}: title already published: {it['title']}")
    return items


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument('--manifest', required=True)
    ap.add_argument('--confirm', required=True)
    ap.add_argument('--privacy', default='private', choices=['private', 'unlisted', 'public'])
    ap.add_argument('--existing', help='video id of an upload that is already on the channel: '
                    'schedule it in place; if the token cannot change status, re-upload it scheduled')
    args = ap.parse_args()
    if args.confirm != 'PUBLISH':
        print('Refusing to publish: confirm input was not PUBLISH (fail-closed).')
        return 2
    if os.environ.get('AUTO_PUBLISH', '').strip().lower() in ('1', 'true', 'yes'):
        print('Refusing to publish: AUTO_PUBLISH is enabled; this script is manual only.')
        return 2
    manifest = json.loads((ROOT / args.manifest).read_text(encoding='utf-8'))
    try:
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
        items = validate(manifest, load_registry(), existing, skip_duplicates=bool(args.existing))
    except Exception as exc:  # noqa: BLE001 - every gate failure is fatal before uploading
        print('REFUSED:', type(exc).__name__, str(exc)[:400], flush=True)
        return 4

    results = []

    def registry_add(r):
        reg = load_registry()
        reg.append({'title': r['title'], 'video_id': r['video_id'], 'url': r['url'],
                    'privacy': r.get('privacy') or args.privacy, 'key': r['key'],
                    'manifest': args.manifest, 'publish_at': r.get('publish_at'),
                    'published_at': dt.datetime.now(dt.timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ')})
        REGISTRY.parent.mkdir(parents=True, exist_ok=True)
        REGISTRY.write_text(json.dumps({'note': 'Every successful upload by this factory; the fail-closed duplicate check reads it.',
                                        'items': reg}, indent=1, ensure_ascii=False) + '\n', encoding='utf-8')

    for it in items:
        path = (ROOT / it['path']) if not Path(it['path']).is_absolute() else Path(it['path'])
        record = {'key': it['key'], 'title': it['title'], 'requested_privacy': args.privacy,
                  'publish_at': it.get('publish_at')}
        try:
            if args.existing and it.get('publish_at'):
                http, payload = pub.set_schedule(args.existing, it['publish_at'])
                if http == 200:
                    record.update(video_id=args.existing, url='https://youtu.be/' + args.existing,
                                  privacy='private', status='SCHEDULED', publish_at=it['publish_at'])
                    print('RESULT', json.dumps(record), flush=True)
                    results.append(record)
                    registry_add(record)
                    continue
                print(f'set_schedule HTTP {http}: {payload} - re-uploading scheduled', flush=True)
            # a scheduled item is private until its time, whatever --privacy says
            video_id = pub.upload(dict(it, path=str(path)), args.privacy, it.get('publish_at'))
            privacy = pub.verify_public(video_id)
            record.update(video_id=video_id, privacy=privacy, url='https://youtu.be/' + video_id,
                          status='UPLOADED' if privacy in (None, args.privacy) else 'UPLOADED_WRONG_PRIVACY')
            if it.get('thumbnail'):
                record['thumbnail'] = 'OK' if pub.set_thumbnail(video_id, str(ROOT / it['thumbnail'])) else 'FAILED'
        except Exception as exc:  # noqa: BLE001 - per-item isolation
            record.update(status='FAILED', error=str(exc)[:500])
        results.append(record)
        print('RESULT', json.dumps(record), flush=True)
        if record['status'] == 'FAILED':
            break                                   # stop on the first failure, never spray

    registry = load_registry()
    for r in results:
        if r['status'].startswith('UPLOADED'):
            if r['status'] != 'SCHEDULED':
                registry.append({'title': r['title'], 'video_id': r['video_id'], 'url': r['url'],
                                 'privacy': r.get('privacy') or args.privacy, 'key': r['key'],
                                 'manifest': args.manifest, 'publish_at': r.get('publish_at'),
                                 'published_at': dt.datetime.now(dt.timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ')})
    REGISTRY.parent.mkdir(parents=True, exist_ok=True)
    REGISTRY.write_text(json.dumps({'note': 'Every successful upload by this factory; the fail-closed duplicate check reads it.',
                                    'items': registry}, indent=1, ensure_ascii=False) + '\n', encoding='utf-8')
    out = os.environ.get('PUBLISH_RESULTS')
    if out:
        Path(out).parent.mkdir(parents=True, exist_ok=True)
        Path(out).write_text(json.dumps({'privacy': args.privacy, 'manifest': args.manifest,
                                         'results': results}, indent=1) + '\n', encoding='utf-8')
    summary = os.environ.get('GITHUB_STEP_SUMMARY')
    if summary:
        with open(summary, 'a', encoding='utf-8') as fh:
            fh.write('## Publication results\n\n')
            for r in results:
                line = f"- **{r['key']}** ({r['status']}) {r.get('error', '')}"
                if r.get('url'):
                    line += ' ' + r['url']
                fh.write(line + '\n')
    good = any(r['status'].startswith('UPLOADED') for r in results)
    print('FINAL-STATUS', 'OK' if good else 'NO-UPLOADS', flush=True)
    return 0 if good else 1


if __name__ == '__main__':
    sys.exit(main())
