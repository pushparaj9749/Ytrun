"""Gate checks for the manifest-driven publisher. No network: only the refusal paths."""
import json
import os
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / 'scripts'))
import publish_items as PI  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent


def manifest(tmp: Path, **over):
    f = tmp / 'final' / 'short-01-FINAL-1080x1920.mp4'
    f.parent.mkdir(parents=True, exist_ok=True)
    f.write_bytes(b'0' * 64)
    item = {'key': 'short-01', 'path': str(f), 'title': 'Voyager 1 Chup Hai? #Shorts',
            'description': 'Hinglish description. Narration: AI voice.', 'tags': ['Voyager 1', 'shorts']}
    item.update(over)
    return {'items': [item]}


class ValidateTests(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self._root = PI.ROOT
        PI.ROOT = self.tmp

    def tearDown(self):
        PI.ROOT = self._root

    def test_valid_manifest_passes_and_returns_items(self):
        m = manifest(self.tmp)
        self.assertEqual(len(PI.validate(m, [], [])), 1)

    def test_missing_render_refuses(self):
        m = manifest(self.tmp, path='final/nope.mp4')
        with self.assertRaises(FileNotFoundError):
            PI.validate(m, [], [])

    def test_bad_metadata_refuses(self):
        m = manifest(self.tmp, title='Voyager [maybe] <test>')      # bracketed alternative
        with self.assertRaises(ValueError):
            PI.validate(m, [], [])
        m = manifest(self.tmp, tags=['x' * 31])                    # tag over 30 chars
        with self.assertRaises(ValueError):
            PI.validate(m, [], [])

    def test_duplicate_title_refuses_even_when_the_api_scan_is_blind(self):
        m = manifest(self.tmp)
        registry = [{'title': 'voyager 1 chup hai? #shorts'}]        # the upload-only token case
        with self.assertRaises(ValueError):
            PI.validate(m, registry, [])
        with self.assertRaises(ValueError):
            PI.validate(m, [], ['Voyager 1 Chup Hai? #Shorts'])

    def test_confirm_gate_stops_before_any_network(self):
        old = sys.argv
        try:
            sys.argv = ['publish_items.py', '--manifest', 'x.json', '--confirm', 'publish', '--privacy', 'private']
            self.assertEqual(PI.main(), 2)
            sys.argv = ['publish_items.py', '--manifest', 'x.json', '--confirm', 'PUBLISH', '--privacy', 'private']
            os.environ['AUTO_PUBLISH'] = 'true'
            self.assertEqual(PI.main(), 2)
        finally:
            os.environ.pop('AUTO_PUBLISH', None)
            sys.argv = old


class RegistryTests(unittest.TestCase):
    def test_registry_is_a_plain_json_list_of_titles(self):
        reg = ROOT / 'production' / 'publish-results' / 'published.json'
        if reg.exists():
            items = json.loads(reg.read_text(encoding='utf-8'))['items']
            self.assertTrue(all('title' in i and 'video_id' in i for i in items))
        else:
            self.skipTest('no uploads yet')


if __name__ == '__main__':
    unittest.main()
