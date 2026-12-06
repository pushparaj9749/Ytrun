"""Pure checks for the standalone Short renderer: plan validation, the 3-second rule,
phrase-synced callouts and the caption hash guard. Nothing here runs ffmpeg."""
import hashlib
import json
import os
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / 'scripts'))
os.environ.setdefault('CAPTIONS', 'estimated')
import align_captions as AC  # noqa: E402
import render_short as RS  # noqa: E402


class PlanTests(unittest.TestCase):
    def test_unknown_move_or_transition_is_refused(self):
        with tempfile.TemporaryDirectory() as d:
            ep = Path(d)
            bad = {'shorts': [{'key': 's', 'voice': 'v.mp3', 'shots': [{'slot': 'a', 'move': 'spin'}]}]}
            (ep / 'shorts.json').write_text(json.dumps(bad))
            with self.assertRaises(RuntimeError):
                RS.load_plan(ep)
            bad['shorts'][0]['shots'] = [{'slot': 'a', 'x': 'flip'}]
            (ep / 'shorts.json').write_text(json.dumps(bad))
            with self.assertRaises(RuntimeError):
                RS.load_plan(ep)
            bad['shorts'][0]['shots'] = [{'explainer': 'magic'}]
            (ep / 'shorts.json').write_text(json.dumps(bad))
            with self.assertRaises(RuntimeError):
                RS.load_plan(ep)


class DurationTests(unittest.TestCase):
    def test_durations_are_scaled_to_the_narration(self):
        shots = [{'slot': 'a', 'dur': 2.5}, {'slot': 'b', 'dur': 2.5, 'x': 'fade', 'xdur': 0.5},
                 {'explainer': 'lightday', 'dur': 6.0}]
        durs = RS.fit_durations(shots, 11.0)
        self.assertAlmostEqual(sum(durs) - 0.04 - 0.5, 11.0, places=2)
        self.assertAlmostEqual(durs[2] / durs[0], 6.0 / 2.5, places=5)

    def test_no_still_may_exceed_three_seconds(self):
        with self.assertRaises(RuntimeError) as cm:
            RS.fit_durations([{'slot': 'a', 'dur': 3.0}, {'slot': 'b', 'dur': 3.0}], 12.0)
        self.assertIn('3.0s', str(cm.exception))

    def test_explainers_may_run_longer(self):
        durs = RS.fit_durations([{'explainer': 'silence', 'dur': 6.0}], 6.04)
        self.assertGreater(durs[0], 3.0)


class CalloutTests(unittest.TestCase):
    CUES = [[0.0, 2.0, 'Agar aap aaj Voyager 1 ko hello bolo ge.'],
            [2.0, 5.0, 'Signal ko wahan tak 24 ghante lagte hain, aur wapas aane mein aur 24.'],
            [5.0, 7.5, 'Ek light-day door pahunch gaya. 25.9 billion kilometre.']]

    def test_phrase_time_and_missing_phrase(self):
        self.assertEqual(RS.time_of_phrase(self.CUES, '24 ghante'), 2.0)
        self.assertEqual(RS.time_of_phrase(self.CUES, '25.9  billion'), 5.0)
        with self.assertRaises(RuntimeError):
            RS.time_of_phrase(self.CUES, 'jo kahin nahi hai')

    def test_phrase_falls_back_when_the_captions_are_spelled_differently(self):
        # whisper may return the Hinglish narration in Devanagari: the Latin phrase is not
        # in any cue, so the callout is placed from the script we control instead of raising.
        dev = [[0.0, 2.0, 'अगर आप आज वॉयजर १ को हेलो बोलोगे।'],
               [2.0, 5.0, 'सिग्नल को वहाँ तक २४ घंटे लगते हैं।'],
               [5.0, 7.5, 'एक लाइट-डे दूर। २५.९ अरब किलोमीटर।']]
        script = ('Agar aap aaj Voyager 1 ko hello bolo ge. Signal ko wahan tak 24 ghante lagte hain. '
                  'Ek light-day door. 25.9 billion kilometre.')
        at = RS.time_of_phrase(dev, '24 ghante', script, 7.5)
        self.assertTrue(0.0 <= at <= 7.5)
        self.assertEqual(RS.PHRASE_METHODS[-1]['how'], 'script-word-index')
        # a cue that only differs in punctuation still matches exactly
        punct = [[0.0, 2.0, 'Signal ko wahan tak, 24 ghante! lagte hain...']]
        self.assertEqual(RS.time_of_phrase(punct, '24   ghante', script, 7.5), 0.0)
        self.assertEqual(RS.PHRASE_METHODS[-1]['how'], 'aligned-exact')
        # without the script there is no fallback, so an absent phrase stays fatal
        with self.assertRaises(RuntimeError):
            RS.time_of_phrase(dev, 'jo kahin nahi hai')

    def test_compose_adds_styles_and_animated_events(self):
        with tempfile.TemporaryDirectory() as d:
            base, out = Path(d) / 'x.ass', Path(d) / 'c.ass'
            AC.write_ass(self.CUES, base, 'short')
            placed = RS.compose_captions(base, self.CUES, [
                {'text': '25.9 BILLION KM', 'sub': 'ek light-day', 'at_text': '25.9 billion'},
                {'text': '24 GHANTE', 'at': 2.3, 'dur': 1.5}], out)
            text = out.read_text(encoding='utf-8')
        self.assertEqual([p['at'] for p in placed], [5.0, 2.3])
        self.assertEqual(text.count('Dialogue:'), 3 + 3)           # 3 cues + 2 callouts + 1 sub
        self.assertIn('Style: Call,DejaVu Sans', text)
        self.assertIn('\\fscx135\\fscy135', text)                      # pop-in
        self.assertIn('25.9 BILLION KM', text)


class CaptionGuardTests(unittest.TestCase):
    def test_aligned_file_is_used_only_with_a_matching_hash(self):
        with tempfile.TemporaryDirectory() as d:
            ep = Path(d)
            (ep / 'captions').mkdir()
            text = 'Ek line. Doosri line.'
            vd = 3.25
            good = AC.episode_hash([text], [vd])
            AC.write_ass([[0.0, 1.0, 'Ek line.'], [1.0, 3.0, 'Doosri line.']],
                         ep / 'captions' / 'short-01-ALIGNED.ass', 'short')
            rep = ep / 'captions' / 'short-01-ALIGNED.json'
            rep.write_text(json.dumps({'ok': True, 'episode_hash': good}))
            self.assertEqual(len(RS.aligned_cues(ep, 'short-01', text, vd)), 2)
            rep.write_text(json.dumps({'ok': True, 'episode_hash': hashlib.sha1(b'x').hexdigest()[:12]}))
            self.assertIsNone(RS.aligned_cues(ep, 'short-01', text, vd))
            rep.write_text(json.dumps({'ok': False, 'episode_hash': good}))
            self.assertIsNone(RS.aligned_cues(ep, 'short-01', text, vd))

    def test_estimate_is_monotonic_and_ends_inside_the_narration(self):
        cues = RS.estimated_cues('Ek line yahan hai. Doosri line bhi hai. Teesri.', 7.0)
        self.assertEqual(len(cues), 3)
        self.assertTrue(all(a < b for a, b, _ in cues))
        self.assertTrue(all(cues[i][1] <= cues[i + 1][0] for i in range(len(cues) - 1)))
        self.assertLessEqual(cues[-1][1], 7.0)


if __name__ == '__main__':
    unittest.main()
