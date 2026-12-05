"""Fetch public view counts for the published videos (no auth needed).

Reads each watch page's embedded player response (viewCount), falling back to
the channel RSS feed's media:statistics. Runs on a GitHub runner because the
sandbox cannot reach youtube.com. Writes production/publish-results/views.json.
"""
import json
import re
import subprocess
import sys
import time

IDS = sys.argv[1:] or [
    'hLsrCrjWh5g', 'eO7vC_rb1ok', '2O6ZPpnpevY', 'OcBTn2RtS6Q', 'hw5hu7SzLD4',   # v2
    '6ZloiHIabGE', 'kBj5K7DgMi8', '8T9tnAH1FyY', 'Fz_UIYDB4go', 'LsgmO7eb2aA',   # v1
]
OUT = 'production/publish-results/views.json'
UA = 'Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/126 Safari/537.36'


def fetch(url):
    return subprocess.run(['curl', '-sL', '-A', UA, '-H', 'Accept-Language: en',
                           '--max-time', '40', url], capture_output=True, text=True).stdout


def parse(html):
    m = re.search(r'"viewCount":"(\d+)"', html)
    title = re.search(r'"title":"([^"]{3,120})"', html)
    channel = re.search(r'"channelId":"(UC[\w-]{20,30})"', html)
    return (int(m.group(1)) if m else None,
            title.group(1) if title else None,
            channel.group(1) if channel else None)


def rss_views(channel_id):
    xml = fetch('https://www.youtube.com/feeds/videos.xml?channel_id=' + channel_id)
    out = {}
    for entry in re.findall(r'<entry>(.*?)</entry>', xml, re.S):
        vid = re.search(r'<yt:videoId>([^<]+)</yt:videoId>', entry)
        stats = re.search(r'<media:statistics views="(\d+)"', entry)
        if vid:
            out[vid.group(1)] = int(stats.group(1)) if stats else None
    return out


def main():
    results, channel_id = [], None
    for vid in IDS:
        html = fetch('https://www.youtube.com/watch?v=' + vid)
        views, title, ch = parse(html)
        channel_id = channel_id or ch
        results.append({'id': vid, 'views': views, 'title': title,
                        'url': 'https://youtu.be/' + vid})
        print(vid, '->', views, '|', (title or '')[:60], flush=True)
        time.sleep(1)
    fallback = {}
    if channel_id:
        fallback = rss_views(channel_id)
    for r in results:
        if r['views'] is None and r['id'] in fallback:
            r['views'] = fallback[r['id']]
            r['views_source'] = 'rss'
        elif r['views'] is not None:
            r['views_source'] = 'watch_page'
    payload = {'fetched_at': time.strftime('%Y-%m-%d %H:%M UTC', time.gmtime()),
               'channel_id': channel_id, 'results': results}
    with open(OUT, 'w', encoding='utf-8') as fh:
        json.dump(payload, fh, indent=1, ensure_ascii=False)
    print('wrote', OUT)


if __name__ == '__main__':
    main()
