import copy
import json
import tempfile
import unittest
from datetime import datetime, timezone
from pathlib import Path
from unittest.mock import patch

from raazverse.factory.discovery import FixtureProvider, near_duplicate, rank
from raazverse.factory.db import connect, add_topic
from raazverse.factory.media import validate_asset, check_video, synthesize_espeak
from raazverse.factory.pipeline import run
from raazverse.factory.recovery import run_stage

ROOT = Path(__file__).resolve().parent.parent
NOW = datetime(2026, 12, 4, tzinfo=timezone.utc)


class ModulesTest(unittest.TestCase):
    def test_rank_and_baseline(self):
        records = FixtureProvider(ROOT/'templates/fixture_candidates.json').discover()
        result = rank(records, NOW)[0]
        self.assertTrue(result['eligible']); self.assertEqual(result['views_per_day'], 3000)
        self.assertEqual(result['baseline_ratio'], 6)
        self.assertEqual(result['source_type'], 'fixture')
        self.assertTrue(near_duplicate('VENUS mystery!', 'venus mystery'))
        self.assertFalse(rank(records, NOW, ['venus rotation versus year'])[0]['eligible'])
        records[0]['baseline_sample_size'] = 1
        self.assertIsNone(rank(records, NOW)[0]['score'])

    def test_asset_metadata_and_unavailable_media(self):
        self.assertTrue(validate_asset({'license': 'CC0'}))
        with tempfile.TemporaryDirectory() as tmp:
            with self.assertRaises(ValueError): check_video(Path(tmp)/'absent.mp4', 'short')
            with patch('raazverse.factory.media.shutil.which', return_value=None):
                with self.assertRaises(RuntimeError): synthesize_espeak('hello', Path(tmp)/'a.wav')

    def test_resume_and_error_redaction(self):
        with connect(':memory:') as con:
            topic = add_topic(con, 'Test topic')
            def fail(): raise ValueError('secret value')
            with self.assertRaises(ValueError): run_stage(con, topic, 'research', fail)
            self.assertEqual(con.execute('SELECT error FROM stage_attempts').fetchone()[0], 'ValueError')
            self.assertEqual(run_stage(con, topic, 'research', lambda: ['report.json']), ['report.json'])
            self.assertEqual(run_stage(con, topic, 'research', lambda: self.fail('must resume')), ['report.json'])
            with self.assertRaises(ValueError): run_stage(con, topic, 'publishing', lambda: [])

    def test_pipeline_unapproved_then_fixture_prompt_and_duplicate(self):
        with tempfile.TemporaryDirectory() as tmp:
            tmp = Path(tmp); fixture = ROOT/'templates/fixture_candidates.json'
            brief = json.loads((ROOT/'examples/venus_brief.json').read_text())
            path = tmp/'brief.json'; path.write_text(json.dumps(brief))
            result = run(fixture, path, tmp/'state.db', tmp/'out', NOW)
            self.assertEqual(result['status'], 'deferred')
            brief['review_status'] = 'approved'; brief['reviewer'] = 'Test reviewer'
            path.write_text(json.dumps(brief))
            result = run(fixture, path, tmp/'state.db', tmp/'out', NOW)
            self.assertEqual(result['status'], 'drafting_pending')
            self.assertEqual(len(result['prompts']), 2)
            self.assertIn('Venus', Path(result['prompts'][0]).read_text())
            self.assertEqual(run(fixture, path, tmp/'state.db', tmp/'out', NOW)['status'], 'deferred')


class AdaptersTest(unittest.TestCase):
    def test_youtube_discovery_with_mock(self):
        from raazverse.factory.youtube_discovery import YouTubeDiscovery
        calls = []
        def fake_get(endpoint, params, key):
            calls.append(endpoint)
            if endpoint == 'search': return {'items': [{'id': {'videoId': 'abc'}}]}
            return {'items': [{'id': 'abc', 'snippet': {'title': 'Mystery', 'channelTitle': 'Example', 'channelId': 'c', 'publishedAt': '2026-12-01T00:00:00Z'}, 'statistics': {'viewCount': '100'}, 'contentDetails': {'duration': 'PT1M'}}]}
        rows = YouTubeDiscovery('mock-key', fake_get).discover('mystery', '2026-12-01T00:00:00Z')
        self.assertEqual(calls, ['search', 'videos'])
        self.assertEqual(rows[0]['views'], 100)
        self.assertEqual(rows[0]['source_type'], 'youtube_api')
        self.assertIsNone(rows[0]['channel_baseline_views_per_day'])
        self.assertNotIn('mock-key', str(rows))

    def test_thumbnail_when_pillow_installed(self):
        from raazverse.factory.thumbnail import create_thumbnail
        try: import PIL
        except ImportError: self.skipTest('optional Pillow not installed')
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp)/'thumb.png'
            create_thumbnail('Venus Ka Raaz', out)
            from PIL import Image
            with Image.open(out) as image: self.assertEqual(image.size, (1280, 720))
            with self.assertRaises(ValueError): create_thumbnail('Single', out)


class ProductionHelpersTest(unittest.TestCase):
    def test_subtitles_and_metadata(self):
        from raazverse.factory.production import subtitles, metadata
        with tempfile.TemporaryDirectory() as tmp:
            path = subtitles(['Pehla raaz.', 'Doosra sach.'], 10, Path(tmp)/'captions.srt')
            self.assertIn('00:00:10,000', Path(path).read_text())
            with self.assertRaises(ValueError): subtitles(['hello'], 0, path)
        result = metadata('Venus Ka Raaz', 'About Venus', ['space'], 'Venus Ka Raaz', 'Space')
        self.assertEqual(result['hashtags'], ['#space'])
        with self.assertRaises(ValueError): metadata('x', '', [], 'text', 'Space')


if __name__ == '__main__': unittest.main()
