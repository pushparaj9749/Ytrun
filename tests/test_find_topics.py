import datetime as dt
import json
import unittest
from pathlib import Path

from scripts import find_topics as FT

NOW = dt.datetime(2026, 12, 4, 12, 0, tzinfo=dt.timezone.utc)
PUB = '2026-12-01T10:00:00Z'

CFG = {
    'language': 'hi', 'region': 'IN', 'lookback_days': 7, 'ratio_min': 3.0,
    'views_min': 1000, 'max_duration_s': 180, 'max_channels': 40,
    'channel_recent_n': 50, 'quota_budget_units': 6000,
    'queries': [{'q': 'space mystery hindi', 'kind': 'any'},
                {'q': 'nasa discovery hindi', 'kind': 'any'}],
    'exclude_terms': ['movie'],
    'brand_fit_terms': ['nasa'],
}


def _video(vid, title, channel_id, views, dur='PT60S', published=PUB):
    return {'id': {'videoId': vid},
            'snippet': {'title': title, 'channelId': channel_id,
                        'channelTitle': {'C-big': 'BigDaily', 'C-small': 'SmallSpace',
                                         'C-new': 'FreshChannel'}[channel_id],
                        'publishedAt': published}}


# Channel normals: BigDaily uploads do ~100k each, SmallSpace ~2-4k, FreshChannel has
# too few videos to judge.
RECENT = {
    'C-big': [100_000] * 10,
    'C-small': [2000, 3000, 4000, 2500],
    'C-new': [900],
}


class FakeYouTube:
    """Routes by path and params; counts quota like the real client."""

    def __init__(self, budget=6000, fail_search=False):
        self.used, self.calls, self.budget = 0, 0, budget
        self.fail_search = fail_search

    def get(self, path, params, units=1):
        if self.used + units > self.budget:
            raise RuntimeError('quota budget exhausted')
        self.used += units
        self.calls += 1
        if path == '/search':
            if self.fail_search:
                raise FT.ApiError(403, 'forbidden')
            items = []
            if params['q'] == 'space mystery hindi':
                items = [_video('v-big', 'Big channel daily upload', 'C-big', None),
                         _video('v-nasa', 'NASA ne Mars par kya dekha?', 'C-small', None),
                         _video('v-movie', 'Space mystery movie trailer', 'C-big', None)]
            else:
                items = [_video('v-nasa', 'NASA ne Mars par kya dekha?', 'C-small', None),
                         _video('v-low', 'chhota video', 'C-small', None),
                         _video('v-long', 'long documentary', 'C-big', None, dur='PT400S'),
                         _video('v-new', 'naya channel', 'C-new', None)]
            return {'items': items}
        if path == '/videos':
            stats = {'v-big': (120_000, 'PT180S'), 'v-nasa': (400_000, 'PT58S'),
                     'v-movie': (900_000, 'PT90S'), 'v-low': (500, 'PT30S'),
                     'v-long': (250_000, 'PT400S'), 'v-new': (80_000, 'PT45S')}
            items = []
            for vid in params['id'].split(','):
                if vid in stats:
                    views, dur = stats[vid]
                    items.append({'id': vid, 'statistics': {'viewCount': str(views)},
                                  'contentDetails': {'duration': dur, 'definition': 'hd'}})
                else:
                    cid = vid.rsplit('-', 1)[0]
                    items.append({'id': vid, 'statistics': {'viewCount': str(RECENT[cid][int(vid.rsplit('-', 1)[1])])},
                                  'contentDetails': {'duration': 'PT60S'}})
            return {'items': items}
        if path == '/channels':
            cid = params['id']
            return {'items': [{'statistics': {'subscriberCount': '5000' if cid == 'C-small' else '900000'},
                               'contentDetails': {'relatedPlaylists': {'uploads': 'UU' + cid}}}]}
        if path == '/playlistItems':
            cid = params['playlistId'][2:]
            ids = [f'{cid}-{i}' for i in range(len(RECENT[cid]))]
            if cid == 'C-big':
                ids = ids + ['v-big']  # the candidate is in its own channel's recent list
            return {'items': [{'contentDetails': {'videoId': v}} for v in ids]}
        raise AssertionError('unexpected path ' + path)


class FindTopicsTests(unittest.TestCase):
    def test_parse_duration(self):
        self.assertEqual(FT.parse_duration('PT1M2S'), 62)
        self.assertEqual(FT.parse_duration('PT1H'), 3600)
        self.assertEqual(FT.parse_duration('P1DT2S'), 86402)
        self.assertIsNone(FT.parse_duration('garbage'))
        self.assertIsNone(FT.parse_duration(None))

    def test_excluded_reason_filters(self):
        base = {'title': 'x', 'views': 5000, 'duration_s': 60}
        self.assertIsNone(FT.excluded_reason(base, CFG))
        self.assertEqual(FT.excluded_reason(dict(base, title='Space movie'), CFG),
                         'excluded term: movie')
        self.assertEqual(FT.excluded_reason(dict(base, views=10), CFG), 'below views_min')
        self.assertEqual(FT.excluded_reason(dict(base, views=None), CFG), 'no view count')
        self.assertEqual(FT.excluded_reason(dict(base, duration_s=400), CFG),
                         'longer than max_duration_s')

    def test_scan_ranks_outliers_with_brand_fit_first(self):
        yt = FakeYouTube()
        res = FT.scan(CFG, FT.ApiSource(yt), NOW)
        ids = [r['id'] for r in res['outliers']]
        # v-big is 1.2x its channel's normal: not an outlier. v-nasa is 145x.
        self.assertEqual(ids, ['v-nasa'])
        top = res['outliers'][0]
        self.assertTrue(top['brand_fit'])
        self.assertEqual(top['views'], 400_000)
        self.assertEqual(top['channel_subscribers'], 5000)
        self.assertEqual(top['url'], 'https://youtu.be/v-nasa')
        self.assertEqual(res['candidates_kept'], 3)  # v-big, v-nasa, v-new
        self.assertEqual(res['errors'], [])

    def test_candidate_is_excluded_from_its_own_channel_median(self):
        yt = FakeYouTube()
        res = FT.scan(CFG, FT.ApiSource(yt), NOW)
        # SmallSpace's other uploads are 2000, 3000, 4000, 2500 -> median 2750.
        self.assertEqual(res['outliers'][0]['channel_median'], 2750)
        self.assertEqual(res['outliers'][0]['channel_recent_n'], 4)

    def test_duplicate_hits_across_queries_are_merged(self):
        yt = FakeYouTube()
        res = FT.scan(CFG, FT.ApiSource(yt), NOW)
        nasa = [r for r in res['outliers'] if r['id'] == 'v-nasa']
        self.assertEqual(len(nasa), 1)
        self.assertEqual(nasa[0]['query'], 'space mystery hindi')

    def test_quota_is_counted_and_within_budget(self):
        yt = FakeYouTube()
        res = FT.scan(CFG, FT.ApiSource(yt), NOW)
        # 2 searches (100 each) + 1 statistics batch + 3 channels x 3 calls.
        self.assertEqual(yt.used, 100 + 100 + 1 + 9)
        self.assertEqual(res['quota']['used_units'], yt.used)
        self.assertLessEqual(yt.used, CFG['quota_budget_units'])

    def test_budget_is_enforced(self):
        yt = FakeYouTube(budget=150)
        with self.assertRaises(RuntimeError):
            FT.scan(CFG, FT.ApiSource(yt), NOW)

    def test_every_search_failing_is_loud(self):
        yt = FakeYouTube(fail_search=True)
        with self.assertRaises(RuntimeError):
            FT.scan(CFG, FT.ApiSource(yt), NOW)

    def test_markdown_lists_rows_and_links(self):
        res = FT.scan(CFG, FT.ApiSource(FakeYouTube()), NOW)
        md = FT.render_markdown(res, CFG)
        self.assertIn('[NASA ne Mars par kya dekha?](https://youtu.be/v-nasa)', md)
        self.assertIn('145.4x', md)
        self.assertIn('SmallSpace (5,000)', md)
        self.assertIn('## API errors', FT.render_markdown(dict(res, errors=['boom']), CFG))

    def test_default_config_fits_its_own_budget(self):
        cfg = json.loads((Path(__file__).resolve().parent.parent / 'brand' / 'topics.json')
                         .read_text(encoding='utf-8'))
        need = FT.estimate_units(cfg, len(cfg['queries']))
        self.assertLessEqual(need, cfg['quota_budget_units'])
        for q in cfg['queries']:
            self.assertIn(q.get('kind', 'any'), ('any', 'short'))
            self.assertTrue(q['q'])


if __name__ == '__main__':
    unittest.main()


class PageSourceTests(unittest.TestCase):
    """The no-API fallback parses YouTube's public results and channel pages."""

    def _page(self, payload):
        return '<html><script>var ytInitialData = ' + json.dumps(payload) + ';</script></html>'

    def _video(self, vid, title, channel, cid, views, age, length):
        return {'videoRenderer': {'videoId': vid,
                                  'title': {'runs': [{'text': title}]},
                                  'ownerText': {'runs': [{'text': channel,
                                                          'navigationEndpoint': {'browseEndpoint': {'browseId': cid}}}]},
                                  'viewCountText': {'simpleText': views},
                                  'publishedTimeText': {'simpleText': age},
                                  'lengthText': {'simpleText': length}}}

    def test_text_parsers(self):
        self.assertEqual(FT.parse_view_text('1,234,567 views'), 1234567)
        self.assertEqual(FT.parse_view_text('1.2M views'), 1200000)
        self.assertEqual(FT.parse_view_text('12K views'), 12000)
        self.assertIsNone(FT.parse_view_text('No views'))
        self.assertEqual(FT.parse_age_text('3 days ago'), 3)
        self.assertEqual(FT.parse_age_text('2 weeks ago'), 14)
        self.assertAlmostEqual(FT.parse_age_text('5 hours ago'), 5 / 24)
        self.assertIsNone(FT.parse_age_text('premiered'))
        self.assertEqual(FT.parse_clock('0:45'), 45)
        self.assertEqual(FT.parse_clock('1:02:03'), 3723)
        self.assertIsNone(FT.parse_clock(''))

    def test_search_page_and_channel_page_parsing(self):
        payload = {'contents': {'twoColumnSearchResultsRenderer': {'primaryContents': {'sectionListRenderer': {'contents': [
            {'itemSectionRenderer': {'contents': [
                self._video('v1', 'NASA ne kya dekha', 'SmallSpace', 'C-small', '400K views', '2 days ago', '0:58'),
                self._video('v2', 'Daily upload', 'BigDaily', 'C-big', '120K views', '1 day ago', '12:00'),
            ]}}]}}}}}
        rows = FT.parse_search_page(self._page(payload))
        self.assertEqual([r['id'] for r in rows], ['v1', 'v2'])
        self.assertEqual(rows[0]['views'], 400000)
        self.assertEqual(rows[0]['channel_id'], 'C-small')
        self.assertEqual(rows[0]['duration_s'], 58)
        self.assertEqual(rows[0]['age_days'], 2)
        self.assertIsNone(FT.parse_search_page('<html>consent</html>'))

        chan = {'contents': {'richGridRenderer': {'contents': [
            {'richItemRenderer': {'content': {'videoRenderer': {'videoId': f'c{i}', 'viewCountText': {'simpleText': f'{v} views'}}}}}
            for i, v in enumerate([2000, 3000, 4000, 2500])]}}}
        self.assertEqual(FT.parse_channel_page(self._page(chan)),
                         [('c0', 2000, None), ('c1', 3000, None), ('c2', 4000, None), ('c3', 2500, None)])

    def test_lockup_view_model_parses_views_and_age(self):
        lv = {'contentImage': {'thumbnailViewModel': {'image': {'sources': [{'url': 'https://i.ytimg.com/vi/vg6oCVVOwS8/hq720.jpg'}]}}},
              'metadata': {'lockupMetadataViewModel': {'title': {'content': 'Zodiac mystery'},
                                                     'metadata': {'contentMetadataViewModel': {'metadataRows': [
                                                         {'metadataParts': [
                                                             {'text': {'content': '60K'}, 'accessibilityLabel': '60K views',
                                                              'leadingIcon': {'name': 'PLAY_ARROW_OUTLINED'}},
                                                             {'text': {'content': '1 day ago'}, 'accessibilityLabel': '1 day ago'}]}]}}}}}
        self.assertEqual(FT.parse_lockup(lv), ('vg6oCVVOwS8', 60000, 1))
        html = '<script>var ytInitialData = ' + json.dumps({'x': [{'richItemRenderer': {'content': {'lockupViewModel': lv}}}]}) + ';</script>'
        self.assertEqual(FT.parse_channel_page(html), [('vg6oCVVOwS8', 60000, 1)])

    def test_page_source_scan_finds_the_same_outlier(self):
        calls = []

        def fetch(method, url, headers=None, timeout=60):
            calls.append(url)
            if 'results?' in url:
                payload = {'x': [{'itemSectionRenderer': {'contents': [
                    self._video('v-nasa', 'NASA ne Mars par kya dekha?', 'SmallSpace', 'C-small', '400K views', '2 days ago', '0:58'),
                    self._video('v-big', 'Big channel daily upload', 'BigDaily', 'C-big', '120K views', '1 day ago', '3:00'),
                ]}}]}
                return self._page(payload)
            if '/channel/C-small/' in url:
                return self._page({'x': [{'richItemRenderer': {'content': {'videoRenderer': {'videoId': f's{i}', 'viewCountText': {'simpleText': f'{v} views'}}}}}
                                          for i, v in enumerate([2000, 3000, 4000, 2500, 5000])]})
            if '/channel/C-big/' in url:
                return self._page({'x': [{'richItemRenderer': {'content': {'videoRenderer': {'videoId': f'b{i}', 'viewCountText': {'simpleText': '100K views'}}}}}
                                          for i in range(8)]})
            raise AssertionError(url)

        src = FT.PageSource(fetch=fetch)
        cfg = dict(CFG, queries=[{'q': 'space mystery hindi', 'kind': 'any'}])
        res = FT.scan(cfg, src, NOW)
        self.assertEqual(res['source'], 'page')
        self.assertEqual([r['id'] for r in res['outliers']], ['v-nasa'])
        self.assertEqual(res['outliers'][0]['ratio'], 133.33)
        self.assertEqual(res['outliers'][0]['channel_median'], 3000)
        self.assertEqual(res['quota']['used_units'], 0)
        self.assertEqual(len(calls), 3)   # one search + two channel pages
        md = FT.render_markdown(res, cfg)
        self.assertIn('Source: YouTube public pages, 3 requests', md)
