"""Public oEmbed verification of published video URLs; writes a JSON report.

Runs on a GitHub runner (full network access) because the sandbox cannot reach
youtube.com. A 200 response means the video resolves publicly (private videos
do not); unlisted videos also resolve, so combine with the publisher's
privacyStatus=public request when judging.
"""
import json
import subprocess
import sys
import time

args = sys.argv[1:]
gone = ['6ZloiHIabGE', 'kBj5K7DgMi8', '8T9tnAH1FyY', 'Fz_UIYDB4go', 'LsgmO7eb2aA']
if '--expect-gone' in args:
    split = args.index('--expect-gone')
    gone = args[split + 1:]
    args = args[:split]
IDS = args or ['hLsrCrjWh5g', 'eO7vC_rb1ok', '2O6ZPpnpevY', 'OcBTn2RtS6Q', 'hw5hu7SzLD4']
OUT = 'production/publish-results/oembed-verification.json'
if '--out' in args:
    OUT = args[args.index('--out') + 1]
    del args[args.index('--out'):args.index('--out') + 2]

results = []
for video_id in IDS + gone:
    expect_gone = video_id in gone
    url = 'https://www.youtube.com/oembed?url=https://youtu.be/%s&format=json' % video_id
    code = subprocess.run(
        ['curl', '-s', '-o', '/tmp/oe.json', '-w', '%{http_code}', url],
        capture_output=True, text=True).stdout.strip()
    record = {'id': video_id, 'oembed_http': code}
    if code == '200':
        data = json.load(open('/tmp/oe.json'))
        record.update(public=True, title=data.get('title'), author=data.get('author_name'),
                      author_url=data.get('author_url'), thumbnail=data.get('thumbnail_url'))
    else:
        record['public'] = False
    record['expected'] = 'gone' if expect_gone else 'public'
    record['pass'] = record['public'] != expect_gone
    results.append(record)
    print(json.dumps(record, ensure_ascii=False), flush=True)
    time.sleep(1)

with open(OUT, 'w', encoding='utf-8') as fh:
    json.dump(results, fh, indent=1, ensure_ascii=False)
print('wrote', OUT)
