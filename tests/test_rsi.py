import json
import tempfile
import unittest
from pathlib import Path
import lab
import rsi


class RecursiveWriting(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.path = Path(tmp.name) / 'lab.sqlite'
        self.db = lab.connect(self.path)
        self.addCleanup(lambda: self.db.close())
        self.learn = []

    def model(self, system, data):
        data = json.loads(data)
        if system == lab.PROMPTS['learner']:
            self.learn.append(data)
            return f'保留读者认可的线索；第{len(self.learn)}项建议'
        if system == lab.PROMPTS['reader']:
            return '补齐因果'
        return '测试题\n\n' + '句' * data['目标正文字数']

    def advance(self):
        return rsi.step(
            self.db, lab.propose, lab.write_pair, lambda row: None, lab.report, self.model
        )

    def test_recursive_trials_survive_restart_and_rollback(self):
        for t in ['竹', '梅']:
            row = lab.write_pair(self.db, t, call=self.model, length=90)
            lab.vote(self.db, row['id'], 'B', '从动作收住')
        topics = ['雪', '风', '雾', '雨', '霜', '露']
        rsi.start(self.db, topics, 2, 1200, '故事', lab.topic_key)
        self.advance()
        with self.assertRaises(ValueError):
            lab.write_pair(self.db, '雪', call=self.model)
        for turn in (1, 2):
            for i in range(6):
                self.advance()
                c = rsi.current(self.db)
                row = lab.read_pair(self.db, rsi.slots(self.db, c)[-1]['id'])
                self.assertEqual(json.loads(row['trace'])['body_lengths'], [1200, 1200])
                self.assertIn('投票', self.advance())
                pick = 'A' if row['swapped'] else 'B'
                lab.vote(
                    self.db,
                    row['id'],
                    'tie' if turn == 1 else pick,
                    '末段解释过多' if turn == 1 else '段落位置恰当',
                )
            self.advance()
            if turn == 1:
                self.db.close()
                self.db = lab.connect(self.path)
                self.advance()
                self.assertEqual(len(self.learn[1]['前轮留出题反馈']), 6)
                self.assertIn('末段解释过多', str(self.learn[1]))
                self.assertEqual(lab.active(self.db)['id'], 1)
        c = rsi.current(self.db)
        self.assertEqual(c['phase'], 'review')
        lab.promote(self.db, c['candidate'])
        self.assertEqual(rsi.current(self.db)['phase'], 'promoted')
        self.assertEqual(rsi.rollback(self.db), 1)
        self.assertEqual(rsi.current(self.db)['phase'], 'rolled_back')
        self.assertEqual(self.db.execute('SELECT COUNT(*) FROM reading').fetchone()[0], 14)

    def test_length_repair_and_abort_without_partial_save(self):
        requests = []

        def short_first(system, data):
            requests.append(system)
            if system == lab.PROMPTS['writer']:
                return '标题\n三字间'
            return self.model(system, data)

        row = lab.write_pair(self.db, '长篇测试', call=short_first, length=2300, form='评论')
        trace = json.loads(row['trace'])
        self.assertEqual(trace['calls'], 4)
        self.assertEqual(trace['body_lengths'], [2300, 2300])
        self.assertIn(lab.PROMPTS['length'], requests)
        with self.assertRaises(ValueError):
            lab.write_pair(self.db, '字数不足', call=lambda *args: '太短', length=1200)
        self.assertEqual(self.db.execute('SELECT COUNT(*) FROM reading').fetchone()[0], 1)
        self.assertEqual(lab.body_length('# 标题\n\n在 AI 里有 12 本书。'), 7)

    def test_old_data_can_still_be_read(self):
        self.db.execute(
            "INSERT INTO reading(kind,topic,topic_key,incumbent,swapped,baseline,variant,trace) VALUES('write','旧','旧',1,0,'甲','乙','{}')"
        )
        self.db.commit()
        self.db.close()
        self.db = lab.connect(self.path)
        self.assertEqual(lab.choices(lab.read_pair(self.db, 1)), ('甲', '乙'))
