import copy
import json
import tempfile
import unittest
from pathlib import Path

from raazverse.factory.config import load_settings, publish_policy, MANDATORY_GATES
from raazverse.factory.db import connect, add_topic, normalize_topic, set_stage, STAGES
from raazverse.factory.quality import evaluate


class FactoryTests(unittest.TestCase):
    def setUp(self):
        self.settings = load_settings()

    def test_config_and_kill_switch(self):
        self.assertTrue(self.settings['automation']['testing_mode'])
        self.assertFalse(publish_policy(self.settings, {})['eligible'])
        self.assertFalse(publish_policy(self.settings, {'AUTO_PUBLISH': 'true'})['eligible'])
        s = copy.deepcopy(self.settings)
        s['automation'].update(auto_publish=True, testing_mode=False)
        self.assertFalse(publish_policy(s, {})['eligible'])
        self.assertFalse(publish_policy(s, {'AUTO_PUBLISH': 'yes'})['eligible'])
        self.assertFalse(publish_policy(s, {'AUTO_PUBLISH': 'false'})['eligible'])
        self.assertTrue(publish_policy(s, {'AUTO_PUBLISH': 'true'})['eligible'])
        s['automation']['testing_mode'] = True
        self.assertFalse(publish_policy(s, {'AUTO_PUBLISH': 'true'})['eligible'])

    def test_config_rejects_missing_and_unsafe_gates(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp)/'settings.json'
            bad = copy.deepcopy(self.settings); bad['quality']['mandatory_gates'] = []
            path.write_text(json.dumps(bad))
            with self.assertRaises(ValueError): load_settings(path)
            bad = copy.deepcopy(self.settings); bad['automation']['testing_mode'] = 'false'
            path.write_text(json.dumps(bad))
            with self.assertRaises(ValueError): load_settings(path)

    def test_db_initialization_and_duplicates(self):
        with tempfile.TemporaryDirectory() as tmp:
            dbpath = Path(tmp)/'new'/'db.sqlite'
            with connect(dbpath) as con:
                topic = add_topic(con, 'Venus: A Mystery!', 'https://example.org/video')
                self.assertEqual(con.execute('SELECT count(*) FROM stages WHERE topic_id=?', (topic,)).fetchone()[0], len(STAGES))
                with self.assertRaises(ValueError): add_topic(con, 'venus a MYSTERY')
                self.assertEqual(con.execute('SELECT count(*) FROM topics').fetchone()[0], 1)
                self.assertEqual(normalize_topic('राज़'), normalize_topic('राज़'))
            with connect(dbpath) as con:
                self.assertEqual(con.execute('SELECT count(*) FROM topics').fetchone()[0], 1)

    def test_stage_transitions(self):
        with connect(':memory:') as con:
            tid = add_topic(con, 'topic')
            with self.assertRaises(ValueError): set_stage(con, tid, 'research', 'succeeded')
            set_stage(con, tid, 'research', 'running')
            set_stage(con, tid, 'research', 'failed')
            set_stage(con, tid, 'research', 'running')
            set_stage(con, tid, 'research', 'succeeded')
            with self.assertRaises(ValueError): set_stage(con, tid, 'research', 'running')
            with self.assertRaises(ValueError): set_stage(con, tid, 'unknown', 'running')

    def test_quality_fail_closed_and_no_publisher(self):
        gates = {g: True for g in MANDATORY_GATES}
        self.assertFalse(evaluate(self.settings, {}, 100)['quality_passed'])
        self.assertFalse(evaluate(self.settings, gates, 79)['quality_passed'])
        gates['originality'] = 1
        self.assertFalse(evaluate(self.settings, gates, 100)['quality_passed'])
        gates['originality'] = True
        s = copy.deepcopy(self.settings); s['automation'].update(auto_publish=True, testing_mode=False)
        result = evaluate(s, gates, 100, {'AUTO_PUBLISH': 'true'})
        self.assertTrue(result['quality_passed']); self.assertTrue(result['policy_eligible'])
        self.assertFalse(result['publishable'])


if __name__ == '__main__': unittest.main()
