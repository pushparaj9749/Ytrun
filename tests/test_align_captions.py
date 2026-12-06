import tempfile
import unittest
from pathlib import Path

from scripts import align_captions as AC


def _heard(*triples):
    return list(triples)


class RomanisationTests(unittest.TestCase):
    def test_devanagari_is_romanised_as_hinglish_is_typed(self):
        self.assertEqual(AC.to_roman('मंगल'), 'mangal')
        self.assertEqual(AC.to_roman('ज़िंदगी'), 'zindagi')
        self.assertEqual(AC.to_roman('जाता'), 'jata')
        self.assertEqual(AC.to_roman('क्या'), 'kya')
        self.assertEqual(AC.to_roman('रुक।'), 'ruk.')

    def test_norm_strips_punctuation_and_lowercases(self):
        self.assertEqual(AC.norm('Mars,'), 'mars')
        self.assertEqual(AC.norm('2024.'), '2024')
        self.assertEqual(AC.norm('है।'), 'hai')

    def test_similarity_rules(self):
        self.assertEqual(AC.similarity('rover', 'rover'), 1.0)
        self.assertGreaterEqual(AC.similarity('jaata', 'jata'), AC.MATCH_MIN)
        self.assertGreaterEqual(AC.similarity('perseverance', 'perserverance'), AC.MATCH_MIN)
        self.assertEqual(AC.similarity('hai', 'he'), 0.0)       # short tokens: exact only
        self.assertLess(AC.similarity('mars', 'venus'), AC.MATCH_MIN)   # never a match


class AlignmentTests(unittest.TestCase):
    TEXT = 'Mars par ek rover ruk jaata hai.'

    def test_perfect_recognition_aligns_every_token(self):
        heard = _heard(('mars', 0.0, 0.4), ('par', 0.4, 0.6), ('ek', 0.6, 0.8),
                       ('rover', 0.8, 1.3), ('ruk', 1.5, 1.8), ('jata', 1.8, 2.2),
                       ('hai', 2.2, 2.5))
        res = AC.align_words(self.TEXT, heard, total=3.0)
        self.assertEqual(res['anchors'], 7)
        self.assertEqual(res['coverage'], 1.0)
        start, end, text = res['cues'][0]
        self.assertAlmostEqual(start, 0.0)
        self.assertAlmostEqual(end, 2.8)       # last word end + hold
        self.assertEqual(text, self.TEXT)

    def test_devanagari_recognition_matches_roman_script(self):
        heard = _heard(('मार्स', 0.0, 0.4), ('पर', 0.4, 0.6), ('एक', 0.6, 0.8),
                       ('रोवर', 0.8, 1.3), ('रुक', 1.5, 1.8), ('जाता', 1.8, 2.2),
                       ('है', 2.2, 2.5))
        res = AC.align_words(self.TEXT, heard)
        self.assertEqual(res['anchors'], 7)

    def test_unmatched_tokens_are_interpolated_between_anchors(self):
        heard = _heard(('mars', 1.0, 1.4), ('hai', 5.0, 5.3))
        tokens = [AC.norm(w) for w in self.TEXT.split()]
        lengths = [max(1, len(w)) for w in self.TEXT.split()]
        times = AC.align_tokens(tokens, heard)
        self.assertEqual(times[0], (1.0, 1.4))
        self.assertIsNone(times[1])
        self.assertEqual(times[-1], (5.0, 5.3))
        full = AC.interpolate(times, lengths, total=6.0)
        # monotonic; the gap between the two anchors is filled from 1.4 to 5.0
        starts = [t[0] for t in full]
        self.assertEqual(starts, sorted(starts))
        self.assertEqual(full[0], (1.0, 1.4))
        self.assertEqual(full[1][0], 1.4)
        self.assertGreater(full[2][0], full[1][0])
        self.assertLessEqual(full[5][1], 5.0)
        self.assertEqual(full[-1], (5.0, 5.3))
        # a late first anchor: everything before it is spread from 0
        late = AC.interpolate(AC.align_tokens(tokens, [('hai', 5.0, 5.3)]), lengths, 6.0)
        self.assertEqual(late[0][0], 0.0)
        self.assertLessEqual(late[5][1], 5.0)
        self.assertEqual(late[6], (5.0, 5.3))
        res = AC.align_words(self.TEXT, heard, total=6.0)
        self.assertAlmostEqual(res['coverage'], 2 / 7)
        self.assertFalse(res['coverage'] >= 0.5)      # a strict minimum would reject it
        strict = AC.align_words(self.TEXT, heard, total=6.0)
        self.assertEqual(strict['cues'][0][2], self.TEXT)

    def test_alignment_is_monotonic_even_with_repeated_words(self):
        text = 'Mars par rover. Mars par rover tha.'
        heard = _heard(('mars', 0.0, 0.3), ('par', 0.3, 0.5), ('rover', 0.5, 0.9),
                       ('mars', 2.0, 2.3), ('par', 2.3, 2.5), ('rover', 2.5, 2.9),
                       ('tha', 2.9, 3.2))
        tokens = [AC.norm(w) for w in text.split()]
        times = AC.align_tokens(tokens, heard)
        matched = [t for t in times if t]
        self.assertEqual(len(matched), 7)
        self.assertEqual([t[0] for t in matched], sorted(t[0] for t in matched))
        self.assertEqual(times[0][0], 0.0)   # first "Mars" binds to the first heard "mars"
        self.assertEqual(times[3][0], 2.0)

    def test_no_heard_words_gives_zero_coverage(self):
        tokens = [AC.norm(w) for w in self.TEXT.split()]
        self.assertEqual(AC.align_tokens(tokens, []), [None] * 7)
        res = AC.align_words(self.TEXT, [], total=3.0)
        self.assertEqual(res['coverage'], 0.0)
        self.assertFalse(res['coverage'] >= AC.MIN_COVERAGE)


class CueTests(unittest.TestCase):
    def test_split_sentences_matches_the_renderer(self):
        text = 'Pehla sentence. Doosra thoda lamba hai kyunki ismein ek extra baat hai jo hum batayenge abhi.'
        parts = AC.split_sentences(text)
        self.assertEqual(parts[0], 'Pehla sentence.')
        self.assertTrue(all(len(p) <= 78 for p in parts))
        self.assertEqual(' '.join(text.split()), ' '.join(' '.join(p.split()) for p in parts))

    def test_cues_never_overlap_and_hold_after_last_word(self):
        text = 'Ek line. Doosri line bhi hai.'
        times = [(0.0, 0.5), (0.5, 1.0), (1.0, 1.5), (1.5, 2.0), (2.0, 2.5), (2.5, 3.0)]
        cues = AC.cues_for(text, times, total=4.0)
        self.assertEqual([c[2] for c in cues], ['Ek line.', 'Doosri line bhi hai.'])
        self.assertAlmostEqual(cues[0][0], 0.0)
        self.assertAlmostEqual(cues[0][1], 0.96)   # next cue start minus 0.04
        self.assertAlmostEqual(cues[1][0], 1.0)
        self.assertAlmostEqual(cues[1][1], 3.3)    # 3.0 + hold
        self.assertTrue(all(cues[i][1] <= cues[i + 1][0] for i in range(len(cues) - 1)))

    def test_estimate_fallback_is_monotonic_and_inside_the_scene(self):
        cues = AC.estimate_cues('Ek. Do. Teen. Chaar.', 10.0)
        self.assertEqual(len(cues), 4)
        self.assertAlmostEqual(cues[0][0], AC.LEAD)
        for a, b in zip(cues, cues[1:]):
            self.assertLess(a[1], b[0])
        self.assertLess(cues[-1][1], 10.0)

    def test_write_ass_styles_and_escaping(self):
        with tempfile.TemporaryDirectory() as d:
            long = AC.write_ass([[0, 1.5, 'Hello {world}\\']], Path(d) / 'long.ass', 'long')
            short = AC.write_ass([[0, 1.5, 'Namaste']], Path(d) / 'short.ass', 'short')
            lt = long.read_text(encoding='utf-8')
            st = short.read_text(encoding='utf-8')
        self.assertIn('PlayResX: 1920', lt)
        self.assertIn('PlayResY: 1080', lt)
        self.assertIn('2,60,60,196,1', lt)
        self.assertIn('PlayResX: 1080', st)
        self.assertIn('PlayResY: 1920', st)
        self.assertIn('2,60,60,450,1', st)
        self.assertIn('Dialogue: 0,0:00:00.00,0:00:01.50,Cap,,0,0,0,,Hello (world)/', lt)
        self.assertIn('Dialogue: 0,0:00:00.00,0:00:01.50,Cap,,0,0,0,,Namaste', st)


class EpisodeTests(unittest.TestCase):
    def test_hash_is_stable_and_sensitive(self):
        a = AC.episode_hash(['Mars par.'], [12.3456])
        b = AC.episode_hash(['Mars par.'], [12.3456])
        c = AC.episode_hash(['Mars par!'], [12.3456])
        d = AC.episode_hash(['Mars par.'], [12.4])
        self.assertEqual(a, b)
        self.assertNotEqual(a, c)
        self.assertNotEqual(a, d)
        self.assertEqual(len(a), 12)

    def test_narration_blocks_in_document_order(self):
        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / 'script.md'
            p.write_text('## Scene 1\n[NARRATOR]\nPehla block.\n\nDoosra line.\n[VISUAL]\nx\n'
                         '## Scene 2\nno narrator here\n## Scene 3\n[NARRATOR]\nTeesra.\n[FACT CHECK]\ny\n',
                         encoding='utf-8')
            self.assertEqual(AC.narration_texts(p), ['Pehla block. Doosra line.', 'Teesra.'])

    def test_retime_keeps_plausible_cues_and_respreads_a_piled_up_tail(self):
        good = [[0.0, 3.0, 'Pehla sentence yahan hai.'], [3.04, 7.0, 'Doosra sentence bhi yahan hai.']]
        bad = [[7.04, 7.07, 'Teesra sentence.'], [7.07, 7.08, 'Chautha sentence bhi hai.']]
        cues, kept, mode = AC.retime(good + bad, total=20.0)
        self.assertEqual((mode, kept), ('hybrid', 2))
        self.assertEqual(cues[:2], good)                     # plausible prefix untouched
        self.assertEqual([c[2] for c in cues], [c[2] for c in good + bad])
        self.assertTrue(all(b - a >= AC.MIN_CUE for a, b, _ in cues))
        self.assertTrue(all(cues[i][1] <= cues[i + 1][0] for i in range(len(cues) - 1)))
        self.assertAlmostEqual(cues[-1][1], 20.0)

    def test_retime_walks_back_until_the_tail_fits_at_a_speakable_rate(self):
        # 200 chars cannot be spoken in the 0.5 s left after the second cue; giving up
        # the second cue leaves 8 s for 250 chars (31 c/s), still too fast -> whole scene
        cues = [[0.0, 2.0, 'A' * 30], [2.04, 9.5, 'B' * 50], [9.54, 9.55, 'C' * 100], [9.55, 9.56, 'D' * 100]]
        out, kept, mode = AC.retime(cues, total=10.0)
        self.assertEqual((mode, kept, out), ('estimated', 0, None))
        # with less text the second cue is given up and the tail fits
        cues[2][2], cues[3][2] = 'C' * 40, 'D' * 40
        out, kept, mode = AC.retime(cues, total=10.0)
        self.assertEqual((mode, kept), ('hybrid', 1))
        self.assertEqual(out[0], cues[0])
        self.assertAlmostEqual(out[-1][1], 10.0)

    def test_retime_leaves_a_sane_scene_alone(self):
        cues = [[0.0, 2.0, 'Ek line yahan hai.'], [2.04, 4.5, 'Doosri line bhi hai.']]
        self.assertEqual(AC.retime(cues, 10.0), (cues, 2, 'aligned'))


if __name__ == '__main__':
    unittest.main()