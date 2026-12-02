import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
import lab


class LabTest(unittest.TestCase):
    def setUp(self):
        root = tempfile.TemporaryDirectory()
        self.addCleanup(root.cleanup)
        self.db = lab.connect(Path(root.name) / 'lab.sqlite3')
        self.addCleanup(self.db.close)
        self.calls = []

    def model(self, system, body):
        self.calls.append((system, body))
        if system in (lab.PROMPTS['writer'], lab.PROMPTS['editor']):
            return '标题\n\n' + '字' * json.loads(body)['目标正文字数'] + str(len(self.calls))
        return '测试反馈'

    def test_source_and_blinding(self):
        with patch.object(lab.secrets, 'randbelow', return_value=1):
            r = lab.write_pair(self.db, '旧船票', call=self.model)
        self.assertEqual(self.calls[0][0], lab.PROMPTS['writer'])
        self.assertEqual(json.loads(self.calls[0][1])['题目'], '旧船票')
        self.assertEqual(len(self.calls), 3)
        self.assertEqual(lab.choices(r), (r['variant'], r['baseline']))
        self.assertEqual(lab.body_length(r['variant']), 801)
        self.assertEqual(lab.vote(self.db, r['id'], 'A', '动作好'), 'challenger')
        with self.assertRaises(ValueError):
            lab.vote(self.db, r['id'], 'B', '重选')

    def test_policy_requires_unseen_repeated_trials(self):
        for topic in ['灯塔', '冰场']:
            r = lab.write_pair(self.db, topic, call=self.model)
            lab.vote(self.db, r['id'], 'tie', '都通顺')
        num, _ = lab.propose(self.db, self.model)
        self.assertEqual(lab.active(self.db)['id'], 1)
        with self.assertRaises(ValueError):
            lab.write_pair(self.db, '灯 塔！', num, self.model)
        for topic in ['琴弦', '邮票', '渡船']:
            for _ in range(2):
                with self.assertRaises(ValueError):
                    lab.promote(self.db, num)
                r = lab.write_pair(self.db, topic, num, self.model)
                lab.vote(self.db, r['id'], 'A' if r['swapped'] else 'B', '更贴题')
        with self.assertRaises(ValueError):
            lab.write_pair(self.db, '邮票', call=self.model)
        self.assertTrue(lab.report(self.db, num)['eligible'])
        lab.promote(self.db, num)
        self.assertEqual(lab.active(self.db)['id'], num)
        with self.assertRaises(ValueError):
            lab.promote(self.db, num)

    def test_ties_and_retries_cannot_erase_losses(self):
        for topic in ['纸', '墨', '笔']:
            for i in range(3):
                with self.db:
                    self.db.execute(
                        "INSERT INTO reading(kind,topic,topic_key,incumbent,challenger,swapped,baseline,variant,trace,choice) VALUES('trial',?,?,1,2,0,'a','b','{}',?)",
                        (topic, topic, ['tie', 'A', 'B'][i]),
                    )
        result = lab.report(self.db, 2)
        self.assertEqual((result['wins'], result['losses'], result['ties']), (0, 3, 3))
        self.assertFalse(result['eligible'])

    def test_failed_generation_writes_no_partial_pair(self):
        def fail(system, body):
            if self.calls:
                raise ValueError('offline')
            return self.model(system, body)

        with self.assertRaises(ValueError):
            lab.write_pair(self.db, '渡口', call=fail)
        self.assertEqual(self.db.execute('SELECT COUNT(*) FROM reading').fetchone()[0], 0)
