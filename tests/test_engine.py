import copy
import csv
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from raazverse.cli import (CATEGORIES, REVIEW_ITEMS, analytics, brief_errors, digest,
                           review_errors, script_checks)

ROOT = Path(__file__).resolve().parent.parent


class EngineTests(unittest.TestCase):
    def setUp(self):
        self.brief = json.loads((ROOT / 'examples/venus_brief.json').read_text())
        self.brief.update(reviewer='Reviewer', review_status='approved')

    def test_brief_gates_and_example(self):
        self.assertEqual(brief_errors(self.brief), [])
        b = copy.deepcopy(self.brief)
        b['review_status'] = 'draft'
        b['claims'][0]['source_ids'] = ['S1', 'S1']
        self.assertGreaterEqual(len(brief_errors(b)), 2)
        b['claims'][0]['status'] = 'certain'
        self.assertTrue(any('status' in e for e in brief_errors(b)))

    def test_example_script_and_narration_only(self):
        script = (ROOT / 'examples/venus_short.md').read_text()
        errors, words, seconds = script_checks(script, 'short', 130)
        self.assertEqual(errors, [])
        self.assertGreater(words, 65)
        self.assertLess(seconds, 60)
        self.assertTrue(script_checks(script, 'long', 130)[0])
        self.assertTrue(script_checks(script.replace('[HUMOUR]', ''), 'short', 130)[0])

    def test_review_gates_and_hashes(self):
        with tempfile.TemporaryDirectory() as tmp:
            b, s = Path(tmp)/'brief', Path(tmp)/'script'
            b.write_text('brief'); s.write_text('script')
            r = {'reviewer': 'A', 'notes': 'Checked', 'brief_sha256': digest(b), 'script_sha256': digest(s),
                 'checks': {x: True for x in REVIEW_ITEMS}, 'scores': dict(CATEGORIES),
                 'factual_accuracy_pass': True, 'originality_pass': True}
            self.assertEqual(review_errors(r, b, s), [])
            r['originality_pass'] = False
            self.assertTrue(review_errors(r, b, s))
            r['originality_pass'] = True
            s.write_text('changed')
            self.assertTrue(any('hash' in e for e in review_errors(r, b, s)))

    def test_analytics_missing_and_format_separation(self):
        report = analytics(ROOT / 'examples/analytics.csv')
        self.assertIn('| long | hook_style | question | intro_30_pct | 2 | 57.5 |', report)
        self.assertIn('| short | hook_style | paradox | viewed_pct | 1 | 68.0 |', report)
        self.assertNotIn('| short | hook_style | paradox | intro_30_pct', report)

    def test_bad_analytics(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp)/'x.csv'
            path.write_text('video_id,format\nx,long\n')
            with self.assertRaises(ValueError): analytics(path)

    def test_cli_full_pipeline_and_provider(self):
        with tempfile.TemporaryDirectory() as tmp:
            tmp = Path(tmp)
            brief = tmp/'brief.json'; script = tmp/'script.md'; review = tmp/'review.json'; prompt = tmp/'prompt.md'
            brief.write_text(json.dumps(self.brief)); script.write_text((ROOT/'examples/venus_short.md').read_text())
            def run(*args):
                return subprocess.run([sys.executable, '-m', 'raazverse', *map(str, args)], cwd=ROOT, capture_output=True, text=True)
            self.assertEqual(run('prompt', brief, '--format', 'short', '--output', prompt).returncode, 0)
            self.assertIn('Venus', prompt.read_text())
            # Minimal provider echoes stdin: checks stdin/stdout adapter without a paid API.
            provider = tmp/'provider.py'; provider.write_text('import sys\nprint(sys.stdin.read())\n')
            result = run('draft', brief, '--format', 'short', '--output', tmp/'draft.md', '--command', f'{sys.executable} {provider}')
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertIn('Venus', (tmp/'draft.md').read_text())
            self.assertEqual(run('new-review', brief, script, '--output', review).returncode, 0)
            self.assertNotEqual(run('check', brief, script, review, '--format', 'short').returncode, 0)
            r = json.loads(review.read_text()); r.update(reviewer='A', notes='Checked', factual_accuracy_pass=True, originality_pass=True, checks={x: True for x in REVIEW_ITEMS}, scores=dict(CATEGORIES))
            review.write_text(json.dumps(r))
            result = run('check', brief, script, review, '--format', 'short')
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertIn('100/100', result.stdout)
            script.write_text(script.read_text() + '\nchanged')
            self.assertNotEqual(run('check', brief, script, review, '--format', 'short').returncode, 0)


if __name__ == '__main__': unittest.main()
