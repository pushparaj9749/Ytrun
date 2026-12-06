"""Pure checks for the NASA library fetcher: pinned items and percent-encoded asset URLs.
Nothing here touches the network."""
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / 'scripts'))
import fetch_broll as FB  # noqa: E402


class UrlTests(unittest.TestCase):
    def test_asset_urls_with_spaces_are_percent_encoded(self):
        u = FB.quote_url('https://images-assets.nasa.gov/video/JPL-2024 a b/collection.json')
        self.assertNotIn(' ', u)
        self.assertIn('%20', u)
        self.assertTrue(u.startswith('https://images-assets.nasa.gov/video/'))  # structure survives

    def test_ordinary_urls_are_untouched(self):
        u = 'https://images-assets.nasa.gov/image/PIA17049/PIA17049~orig.jpg'
        self.assertEqual(FB.quote_url(u), u)


class PinTests(unittest.TestCase):
    def test_a_pinned_slot_is_looked_up_by_id_before_any_query(self):
        seen = []

        def fake_search(query='', media_type='image', page_size=12, nasa_id=''):
            seen.append((query, nasa_id))
            return []

        real = FB.nasa_search
        FB.nasa_search = fake_search
        try:
            slot = {'id': 'x', 'kind': 'image', 'nasa_id': 'PIA04495',
                    'queries': ['Artist Concept of Voyager']}
            with tempfile.TemporaryDirectory() as d:
                try:
                    FB.resolve_slot(slot, Path(d) / 'broll', Path(d) / 'prev')
                except Exception:  # noqa: BLE001 - only the lookup order matters here
                    pass
        finally:
            FB.nasa_search = real
        self.assertEqual(seen[0], ('', 'PIA04495'))
        self.assertEqual(seen[1], ('Artist Concept of Voyager', ''))

    def test_an_unpinned_slot_only_runs_its_queries(self):
        seen = []

        def fake_search(query='', media_type='image', page_size=12, nasa_id=''):
            seen.append((query, nasa_id))
            return []

        real = FB.nasa_search
        FB.nasa_search = fake_search
        try:
            slot = {'id': 'y', 'kind': 'image', 'queries': ['a', 'b']}
            with tempfile.TemporaryDirectory() as d:
                try:
                    FB.resolve_slot(slot, Path(d) / 'broll', Path(d) / 'prev')
                except Exception:  # noqa: BLE001
                    pass
        finally:
            FB.nasa_search = real
        self.assertEqual(seen, [('a', ''), ('b', '')])


if __name__ == '__main__':
    unittest.main()
