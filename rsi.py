"""Persistent, bounded preference-policy search for Second Draft Lab."""

import json
from pathlib import Path

DEFAULT_TOPICS = Path(__file__).with_name('topics.txt')


def install(db):
    db.executescript(
        """
        CREATE TABLE IF NOT EXISTS rsi_cycle (
            id INTEGER PRIMARY KEY, base INTEGER NOT NULL, candidate INTEGER, previous INTEGER,
            round INTEGER NOT NULL, budget INTEGER NOT NULL, phase TEXT NOT NULL,
            topics TEXT NOT NULL, length INTEGER NOT NULL, form TEXT NOT NULL);
        CREATE UNIQUE INDEX IF NOT EXISTS one_cycle ON rsi_cycle((1))
            WHERE phase IN ('search','review');
        CREATE TABLE IF NOT EXISTS rsi_rule (
            policy INTEGER PRIMARY KEY, cycle INTEGER, round INTEGER, previous INTEGER);
        CREATE TABLE IF NOT EXISTS rsi_slot (
            cycle INTEGER, round INTEGER, slot INTEGER, reading INTEGER UNIQUE,
            PRIMARY KEY(cycle,round,slot));
        CREATE TABLE IF NOT EXISTS policy_log (
            id INTEGER PRIMARY KEY, action TEXT, old INTEGER, new INTEGER,
            at TEXT DEFAULT CURRENT_TIMESTAMP);
    """
    )


def current(db):
    return db.execute('SELECT * FROM rsi_cycle ORDER BY id DESC LIMIT 1').fetchone()


def pending_cycle(db):
    row = current(db)
    return row if row and row['phase'] in ('search', 'review') else None


def start(db, topics, rounds, length, form, key):
    if not 1 <= rounds <= 4:
        raise ValueError('每次 RSI 可安排 1 至 4 轮')
    with db:
        db.execute('BEGIN IMMEDIATE')
        if pending_cycle(db):
            raise ValueError('已有 RSI 在进行，使用 rsi step 或 rsi status')
        used = {r[0] for r in db.execute('SELECT DISTINCT topic_key FROM reading')}
        plan = []
        for line in topics:
            topic = line.strip()
            canonical = key(topic)
            if canonical and canonical not in used and len(topic) <= 500:
                plan.append(topic)
                used.add(canonical)
            if len(plan) == rounds * 3:
                break
        if len(plan) < rounds * 3:
            raise ValueError(f'需要 {rounds*3} 个未用过的不同题，可用 --topics 指定每行一题的文件')
        base = db.execute('SELECT id FROM policy WHERE active=1').fetchone()[0]
        voted = db.execute(
            """SELECT COUNT(DISTINCT topic_key) FROM
                              (SELECT topic_key FROM reading WHERE kind='write' AND incumbent=?
                               AND choice IS NOT NULL ORDER BY id DESC LIMIT 8)""",
            (base,),
        ).fetchone()[0]
        if voted < 2:
            raise ValueError('请先在当前规则下读两个不同的创作题并投票，再开启 RSI')
        db.execute(
            "INSERT INTO rsi_cycle(base,round,budget,phase,topics,length,form) VALUES(?,1,?,'search',?,?,?)",
            (base, rounds, json.dumps(plan, ensure_ascii=False), length, form),
        )
    return current(db)


def guard(db, key, normalize, ticket, candidate, length, form):
    cycle = pending_cycle(db)
    if ticket:
        cid, turn, slot = ticket
        if not cycle or (cid, turn, candidate, length, form) != (
            cycle['id'],
            cycle['round'],
            cycle['candidate'],
            cycle['length'],
            cycle['form'],
        ):
            raise ValueError('RSI 状态已改变，重新运行 rsi step')
        topics = json.loads(cycle['topics'])
        if not 0 <= slot < 6 or key != normalize(topics[(turn - 1) * 3 + slot // 2]):
            raise ValueError('留出题与本轮计划不符')
        if db.execute(
            'SELECT 1 FROM rsi_slot WHERE cycle=? AND round=? AND slot=?', ticket
        ).fetchone():
            raise ValueError('本次读稿已生成，使用 rsi status 查看')
    elif cycle and key in {normalize(t) for t in json.loads(cycle['topics'])}:
        raise ValueError('这是当前 RSI 预留的新题，请通过 rsi step 生成')
    elif candidate and db.execute('SELECT 1 FROM rsi_rule WHERE policy=?', (candidate,)).fetchone():
        raise ValueError('该候选由 RSI 管理，请通过 rsi step 运行')


def slots(db, c):
    return list(
        db.execute(
            """SELECT s.slot,r.id,r.choice FROM rsi_slot s JOIN reading r ON r.id=s.reading
                              WHERE s.cycle=? AND s.round=? ORDER BY s.slot""",
            (c['id'], c['round']),
        )
    )


def status(db):
    c = current(db)
    if not c:
        return '还没有 RSI 实验。先读两组不同题目的稿子、投票并写评语，再运行 rsi start。'
    votes = slots(db, c)
    phases = {
        'search': '试验中',
        'review': '达标，等待启用',
        'exhausted': '已用完轮数',
        'stopped': '已停止',
        'promoted': '已启用',
        'rolled_back': '已回退',
    }
    pending = [str(v['id']) for v in votes if not v['choice']]
    label = f"RSI #{c['id']} · {phases[c['phase']]} · 第 {c['round']}/{c['budget']} 轮 · {c['form']} {c['length']} 字"
    return (
        label
        + f"\n当前轮已投 {sum(bool(v['choice']) for v in votes)}/6 票；候选规则 {c['candidate'] or '尚未提出'}"
        + ('；待投读稿 #' + ', #'.join(pending) if pending else '')
    )


def step(db, propose, write_pair, show, report, call):
    c = pending_cycle(db)
    if not c or c['phase'] == 'review':
        return status(db)
    if c['candidate'] is None:
        num, rule = propose(db, call, cycle=c)
        return f'第 {c["round"]} 轮候选 #{num}\n{rule}\n再次运行 rsi step 生成第一组留出题。'
    votes = slots(db, c)
    waiting = next((v for v in votes if not v['choice']), None)
    if waiting:
        return f"请先读稿并投票：show {waiting['id']}，然后 vote {waiting['id']} A/B/tie --why 理由"
    slot = len(votes)
    if slot < 6:
        topic = json.loads(c['topics'])[(c['round'] - 1) * 3 + slot // 2]
        row = write_pair(
            db,
            topic,
            c['candidate'],
            call,
            c['length'],
            c['form'],
            ticket=(c['id'], c['round'], slot),
        )
        show(row)
        return f"投票后继续：vote {row['id']} A/B/tie --why 理由，再运行 rsi step。"
    passed = report(db, c['candidate'])['eligible']
    with db:
        db.execute('BEGIN IMMEDIATE')
        if passed or c['round'] == c['budget']:
            phase = 'review' if passed else 'exhausted'
            cur = db.execute(
                "UPDATE rsi_cycle SET phase=? WHERE id=? AND round=? AND phase='search'",
                (phase, c['id'], c['round']),
            )
        else:
            cur = db.execute(
                """UPDATE rsi_cycle SET round=round+1,previous=candidate,candidate=NULL
                                WHERE id=? AND round=? AND phase='search'""",
                (c['id'], c['round']),
            )
        if cur.rowcount != 1:
            raise ValueError('实验已推进，请查看 rsi status')
    return status(db)


def stop(db):
    with db:
        cur = db.execute("UPDATE rsi_cycle SET phase='stopped' WHERE phase IN ('search','review')")
        if not cur.rowcount:
            raise ValueError('没有正在进行的 RSI 实验')


def rollback(db):
    with db:
        db.execute('BEGIN IMMEDIATE')
        rule = db.execute('SELECT id,parent FROM policy WHERE active=1').fetchone()
        if rule['parent'] is None:
            raise ValueError('当前为初始规则，无上一个版本')
        db.execute("UPDATE rsi_cycle SET phase='stopped' WHERE phase IN ('search','review')")
        db.execute(
            "UPDATE rsi_cycle SET phase='rolled_back' WHERE candidate=? AND phase='promoted'",
            (rule['id'],),
        )
        db.execute('UPDATE policy SET active=0 WHERE id=?', (rule['id'],))
        db.execute('UPDATE policy SET active=1 WHERE id=?', (rule['parent'],))
        db.execute(
            "INSERT INTO policy_log(action,old,new) VALUES('rollback',?,?)",
            (rule['id'], rule['parent']),
        )
    return rule['parent']
