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
