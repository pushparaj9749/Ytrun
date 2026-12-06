import unittest

from scripts.publish_youtube import (LONG_ITEM, SHORTS, build_metadata, is_duplicate)


class PublishMetadataTests(unittest.TestCase):
    def test_long_metadata_is_public_and_not_for_kids(self):
        meta = build_metadata(LONG_ITEM)
        self.assertEqual(meta['status']['privacyStatus'], 'public')
        self.assertFalse(meta['status']['selfDeclaredMadeForKids'])
        self.assertEqual(meta['snippet']['categoryId'], '28')

    def test_titles_fit_youtube_limit(self):
        for item in [LONG_ITEM] + SHORTS:
            meta = build_metadata(item)
            self.assertLessEqual(len(meta['snippet']['title']), 100)
            self.assertLessEqual(len(meta['snippet']['description']), 5000)

    def test_privacy_argument_is_respected(self):
        meta = build_metadata(LONG_ITEM, privacy='private')
        self.assertEqual(meta['status']['privacyStatus'], 'private')

    def test_invalid_title_rejected(self):
        with self.assertRaises(ValueError):
            build_metadata(dict(LONG_ITEM, title='x'))

    def test_duplicate_detection_ignores_case_and_spacing(self):
        existing = ['Black  Hole Ki Pehli Tasveer: Andhare Ki Photo Kaise Li?']
        self.assertTrue(is_duplicate(existing, LONG_ITEM['title']))
        self.assertFalse(is_duplicate(existing, 'Some Other Video'))


if __name__ == '__main__':
    unittest.main()


class MetadataHygieneTests(unittest.TestCase):
    """Leaked generator text must fail closed before it reaches YouTube."""

    def test_leaked_alternatives_are_rejected(self):
        bad = LONG_ITEM['title'] + ' Other options (YOUTUBE_RULES angles): A, B'
        with self.assertRaises(ValueError):
            build_metadata(dict(LONG_ITEM, title=bad))

    def test_bracketed_alternatives_and_angle_brackets_rejected(self):
        for title in ('Mars Par Zindagi? [alt: Mars Ka Raaz]', 'A <b>title</b>',
                      'Mars  Par   Zindagi'):
            with self.assertRaises(ValueError):
                build_metadata(dict(LONG_ITEM, title=title))

    def test_tag_budget_enforced(self):
        many = ['tag%02d' % i for i in range(60)]      # 60 x 5 = 300 chars, fine
        build_metadata(dict(LONG_ITEM, tags=many))
        with self.assertRaises(ValueError):
            build_metadata(dict(LONG_ITEM, tags=['x' * 31]))
        with self.assertRaises(ValueError):
            build_metadata(dict(LONG_ITEM, tags=['abcdefghij' * 51]))

    def test_clean_titles_pass_unchanged(self):
        meta = build_metadata(LONG_ITEM)
        self.assertEqual(meta['snippet']['title'], LONG_ITEM['title'].strip())
