"""Manual, fail-closed YouTube publisher for episode 02 (Mars).

Reuses the OAuth, upload, duplicate-check and thumbnail helpers that are already
covered by tests/test_youtube_publish.py, so this file only supplies the episode's
own metadata. Runs inside GitHub Actions where the OAuth client secrets and the
refresh token arrive as environment variables. Never prints tokens.

Fail-closed: the workflow dispatch input must equal PUBLISH, and AUTO_PUBLISH must not
be set to a truthy value.
"""
from __future__ import annotations

import argparse
import json
import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from publish_youtube import Publisher, is_duplicate  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
EP = ROOT / 'production' / '02-mars-life'

CREDITS = (
    'FOOTAGE AND IMAGERY CREDITS\n'
    'All NASA footage and imagery is used via the NASA Image and Video Library under '
    'NASA media usage guidelines (NASA content is generally not subject to copyright in '
    'the United States; credit is requested). Per-clip source URLs, NASA IDs and credit '
    'strings are recorded in this repository at production/02-mars-life/broll/manifest.json '
    'and are shown on screen as a "FOOTAGE / ..." credit for every shot. Credits include '
    'NASA/JPL-Caltech, NASA/JPL-Caltech/MSSS, NASA/JPL-Caltech/ASU, NASA/JPL-Caltech/'
    'University of Arizona, NASA/JPL/USGS, NASA Goddard Space Flight Center, NASA Kennedy '
    'Space Center, NASA/Ames Research Center and the Norwegian Defence Research '
    'Establishment (FFI).\n'
    'The Mars Sample Return lander image is NASA concept art of a mission that was never '
    'flown and is labelled CONCEPT on screen.\n'
)

DISCLOSURE = (
    'DISCLOSURE\n'
    'Narration is AI-generated from an original script. The five motion-graphic '
    'explainers are original animations made for this video and are labelled '
    '"ORIGINAL ANIMATION" on screen; they are not observations. NASA has not announced '
    'that life was found on Mars: the Cheyava Falls / Sapphire Canyon result is a '
    'POTENTIAL biosignature that still requires laboratory study of a returned sample.\n'
)

LONG_TITLE = 'Kya Mars Par Kabhi Zindagi Thi? Ek Pathar, Aur Ek Raaz Jo Mars Par Phansa Hai'
LONG_DESC = (
    'Mars par ek laal pathar mila, jis par "cheetah ke dhabbe" hain. NASA ne ise '
    'potential biosignature kaha - lekin jindagi milne ki pehchaan abhi nahi hui. Aur jo '
    'mission us sample ko Earth par laane wala tha, wo January 2026 mein cancel ho gaya. '
    'Is RAAZVERSE episode mein hum Jezero Crater, Perseverance rover, vivianite aur '
    'greigite, RIMFAX ka dafan delta, aur Mars ne apna paani kaise khoya - ye sab '
    'samajhte hain. Fact, hypothesis aur speculation ko alag-alag rakha gaya hai.\n\n'
    + CREDITS + '\n' + DISCLOSURE + '\n'
    'SOURCES\n'
    'NASA (10 Sep 2025) potential biosignature: '
    'https://www.nasa.gov/news-release/nasa-says-mars-rover-discovered-potential-biosignature-last-year/\n'
    'Nature paper (Hurowitz et al.): https://www.nature.com/articles/s41586-025-09413-0\n'
    'Planetary Society explainer: '
    'https://www.planetary.org/articles/a-biosignature-on-mars-unpacking-perseverances-cheyava-falls-find\n'
    'NASA MAVEN atmospheric loss: '
    'https://www.nasa.gov/news-release/nasa-mission-reveals-speed-of-solar-wind-stripping-martian-atmosphere/\n'
    'Mars Sample Return cancelled (Science/AAAS): '
    'https://www.science.org/content/article/nasa-s-mars-sample-return-mission-dead\n'
    'NASA Mars Sample Return: https://science.nasa.gov/mission/mars-sample-return/\n'
    'Buried delta, RIMFAX (Reuters): '
    'https://www.reuters.com/science/nasa-rover-detects-some-oldest-evidence-water-flowing-mars-2026-03-18/\n'
    'Ancient lake confirmed (UCLA): '
    'https://newsroom.ucla.edu/releases/ancient-lake-mars-perseverance-rover-life-samples\n\n'
    '#Mars #Perseverance #JezeroCrater #MarsSampleReturn #SpaceMystery #RAAZVERSE'
)
LONG_TAGS = ['Mars', 'Perseverance rover', 'Jezero Crater', 'Cheyava Falls',
             'potential biosignature', 'Mars Sample Return', 'RIMFAX',
             'life on Mars', 'space documentary', 'Hinglish', 'RAAZVERSE',
             'Mars in hindi', 'NASA Mars']

SHORTS = [
    {
        'key': 'short-01',
        'path': 'production/02-mars-life/final/short-01-FINAL-1080x1920.mp4',
        'title': 'Mars Ke Pathar Par "Cheetah Ke Dhabbe" #Shorts',
        'description': (
            'Mars par ek laal pathar, aur us par chhote kaale dhabbe. NASA ne kaha '
            'potential biosignature - jindagi milne ki pehchaan abhi nahi hui. '
            'Vivianite aur greigite kya hain, aur ye raaz ek sealed tube mein kyun band hai.\n\n'
            'Imagery: NASA/JPL-Caltech via NASA Image and Video Library. Explainer: original '
            'animation, observation nahi. Narration: AI voice. Full video: {LONG_URL}\n\n'
            '#Mars #Shorts #RAAZVERSE #Perseverance'),
        'tags': ['Mars', 'Cheyava Falls', 'biosignature', 'shorts', 'RAAZVERSE',
                 'Perseverance', 'space facts'],
    },
    {
        'key': 'short-02',
        'path': 'production/02-mars-life/final/short-02-FINAL-1080x1920.mp4',
        'title': 'Mars Par Pehle Nadiyan Behthi Thin? #Shorts',
        'description': (
            'Aaj Mars sookha hai, lekin teen-chaar billion saal pehle wahan nadiyan, jheelien '
            'aur delta the. Phir magnetic field band hua aur solar wind ne atmosphere '
            'khaani shuru kar di - MAVEN ke mutaabik aaj bhi lagbhag 100 gram har second.\n\n'
            'Imagery: NASA/JPL-Caltech and NASA GSFC via NASA Image and Video Library. '
            'Explainer: original animation, observation nahi. Narration: AI voice. '
            'Full video: {LONG_URL}\n\n#Mars #Shorts #RAAZVERSE #MAVEN'),
        'tags': ['Mars', 'MAVEN', 'solar wind', 'water on Mars', 'shorts', 'RAAZVERSE'],
    },
    {
        'key': 'short-03',
        'path': 'production/02-mars-life/final/short-03-FINAL-1080x1920.mp4',
        'title': 'Mars Ke Samples Wapas Aane Wale Nahi #Shorts',
        'description': (
            'Mars par ek pathar hai jisme zindagi ka sabse strong ishara mila hai. Usse Earth '
            'par laane wala Mars Sample Return mission January 2026 mein cancel ho gaya - '
            'kharcha 11 billion dollar tak pahunch chuka tha. Samples ab Mars par hi hain.\n\n'
            'Imagery: NASA/JPL-Caltech and NASA Kennedy Space Center via NASA Image and '
            'Video Library; the Mars Sample Return lander image is NASA concept art of a '
            'mission that never flew. Narration: AI voice. Full video: {LONG_URL}\n\n'
            '#Mars #MarsSampleReturn #Shorts #RAAZVERSE'),
        'tags': ['Mars Sample Return', 'Mars', 'NASA', 'shorts', 'RAAZVERSE',
                 'Perseverance samples'],
    },
    {
        'key': 'short-04',
        'path': 'production/02-mars-life/final/short-04-FINAL-1080x1920.mp4',
        'title': 'Zameen Ke Neeche Chhupa Doosra Delta #Shorts',
        'description': (
            'Rover ke radar ne Jezero Crater mein 35 metre neeche tak jhaanka - aur wahan ek '
            'poora dafan delta mila, jo upar wale se bhi purana. Matlab Mars par paani ek '
            'baar nahi, kai daur tak beha.\n\n'
            'Imagery: NASA/JPL-Caltech via NASA Image and Video Library. Radar '
            'cross-section: original animation, observation nahi. Narration: AI voice. '
            'Full video: {LONG_URL}\n\n#Mars #RIMFAX #Shorts #RAAZVERSE #JezeroCrater'),
        'tags': ['Mars', 'RIMFAX', 'Jezero Crater', 'delta', 'shorts', 'RAAZVERSE'],
    },
]

LONG_ITEM = {
    'key': 'long',
    'path': 'production/02-mars-life/final/mars-life-FINAL-1080p.mp4',
    'title': LONG_TITLE,
    'description': LONG_DESC,
    'tags': LONG_TAGS,
    'thumbnail': 'production/02-mars-life/thumbnail.jpg',
}


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument('--confirm', required=True)
    ap.add_argument('--items', default='all', choices=['all', 'long', 'shorts'])
    ap.add_argument('--privacy', default='public',
                    choices=['public', 'unlisted', 'private'])
    args = ap.parse_args()
    if args.confirm != 'PUBLISH':
        print('Refusing to publish: confirm input was not PUBLISH (fail-closed).')
        return 2
    if os.environ.get('AUTO_PUBLISH', '').strip().lower() in ('1', 'true', 'yes'):
        print('Refusing to publish: AUTO_PUBLISH is enabled; this script is manual only.')
        return 2
    wanted = ([LONG_ITEM] if args.items in ('all', 'long') else []) + \
             (SHORTS if args.items in ('all', 'shorts') else [])
    missing = [it['path'] for it in wanted if not (ROOT / it['path']).exists()]
    if missing:
        print('Missing render(s), refusing to publish:', ', '.join(missing))
        return 4
    try:
        return _run(args)
    except Exception as exc:  # noqa: BLE001
        print('FINAL-STATUS FATAL', type(exc).__name__, str(exc)[:300], flush=True)
        return 1


def _run(args) -> int:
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
    results, long_url = [], ''
    for item in plan:
        record = {'key': item['key'], 'title': item['title']}
        if is_duplicate(existing, item['title']):
            record.update(status='SKIPPED_DUPLICATE')
            results.append(record)
            print('RESULT', json.dumps(record), flush=True)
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
                          status='UPLOADED' if privacy == args.privacy
                          else 'UPLOADED_UNVERIFIED')
            if item.get('thumbnail'):
                record['thumbnail'] = ('OK' if pub.set_thumbnail(video_id, item['thumbnail'])
                                       else 'FAILED')
            if item['key'] == 'long':
                long_url = record['url']
        except Exception as exc:  # noqa: BLE001 - per-item isolation
            record.update(status='FAILED', error=str(exc)[:500])
            results.append(record)
            print('RESULT', json.dumps(record), flush=True)
            if 'quota' in str(exc).lower():
                break
            continue
        results.append(record)
        print('RESULT', json.dumps(record), flush=True)

    summary_path = os.environ.get('GITHUB_STEP_SUMMARY')
    if summary_path:
        with open(summary_path, 'a', encoding='utf-8') as fh:
            fh.write('## Publication results\n')
            for record in results:
                line = '- **%s** (%s): %s' % (record['key'], record['status'],
                                              record.get('error', ''))
                if record.get('url'):
                    line += ' ' + record['url']
                fh.write(line + '\n')
    good = any(r['status'].startswith('UPLOADED') for r in results)
    print('FINAL-STATUS', 'OK' if good else 'NO-UPLOADS', json.dumps(results), flush=True)
    return 0 if good else 1


if __name__ == '__main__':
    sys.exit(main())
