"""Read-only YouTube Data API adapter. No credential logging or uploads."""
import json
from urllib.parse import urlencode
from urllib.request import Request, urlopen

BASE = 'https://www.googleapis.com/youtube/v3/'


def http_get(endpoint, params, api_key):
    if endpoint not in ('search', 'videos'): raise ValueError('unsupported endpoint')
    # Fixed host and key in header, never URL; callers must not log provider exceptions.
    request = Request(BASE + endpoint + '?' + urlencode(params), headers={'x-goog-api-key': api_key})
    with urlopen(request, timeout=20) as response:
        return json.load(response)


class YouTubeDiscovery:
    def __init__(self, api_key, get=http_get):
        if not api_key: raise ValueError('YouTube API key required')
        self._key, self._get = api_key, get

    def discover(self, query, published_after, max_results=25):
        if not 1 <= max_results <= 50: raise ValueError('max_results must be 1..50')
        search = self._get('search', {'part': 'snippet', 'type': 'video', 'q': query,
            'publishedAfter': published_after, 'maxResults': max_results, 'order': 'date'}, self._key)
        items = search.get('items', [])
        ids = [x.get('id', {}).get('videoId') for x in items if x.get('id', {}).get('videoId')]
        if not ids: return []
        details = self._get('videos', {'part': 'snippet,statistics,contentDetails', 'id': ','.join(ids)}, self._key)
        records = []
        for item in details.get('items', []):
            snippet, stats = item.get('snippet', {}), item.get('statistics', {})
            if 'viewCount' not in stats: continue
            video_id = item['id']
            records.append({'title': snippet.get('title'), 'video_id': video_id,
                'channel_name': snippet.get('channelTitle'), 'channel_id': snippet.get('channelId'),
                'video_url': 'https://www.youtube.com/watch?v=' + video_id,
                'published_at': snippet.get('publishedAt'), 'views': int(stats['viewCount']),
                'likes': int(stats['likeCount']) if 'likeCount' in stats else None,
                'comments': int(stats['commentCount']) if 'commentCount' in stats else None,
                'duration_iso8601': item.get('contentDetails', {}).get('duration'), 'source_type': 'youtube_api',
                'channel_baseline_views_per_day': None, 'baseline_sample_size': 0})
        return records
