"""Second Draft Lab · 生成、盲读和验证中文短文。Python 3.9+，仅标准库。"""
import argparse
import contextlib
import hashlib
import json
import os
from pathlib import Path
import secrets
import sqlite3
import subprocess
import sys
import tempfile
import unicodedata

ROOT = Path(__file__).resolve().parent
MODEL = 'gpt-6.2-astra'
EFFORT = 'xhigh'
SOURCE = ROOT / 'vendor/cat-meme/cat-meme.md'
SOURCE_HASH = 'c6e221987269dacb5794f2bb905dd7f40831546881f603ce7f53af532c317b73'
INITIAL = '当一个动作已经表达了失落，试着在动作处结束；如果意思仍然不清楚，可以留一句点题。'
PROMPTS = {p.stem: p.read_text(encoding='utf-8') for p in (ROOT / 'prompts').glob('*.md')}


def encode(obj):
    return json.dumps(obj, ensure_ascii=False, sort_keys=True)


def topic_key(s):
    return ''.join(c for c in unicodedata.normalize('NFKC', s).casefold() if c.isalnum())


def original():
    data = SOURCE.read_bytes()
    if hashlib.sha256(data).hexdigest() != SOURCE_HASH:
        raise ValueError('原版提示词校验失败')
    return data.decode('utf-8')


def generate(system, payload):
    # Only the instruction, supplied text and an empty working directory enter the call.
    with tempfile.TemporaryDirectory(prefix='second-draft-') as directory:
        path = Path(directory)
        (path/'instructions.txt').write_text(system, encoding='utf-8')
        args = ['codex', 'exec', '--ignore-user-config', '--ephemeral', '--skip-git-repo-check',
                '--sandbox', 'read-only', '-m', MODEL, '-c', 'model_reasoning_effort="' + EFFORT + '"',
                '-c', 'model_instructions_file=' + json.dumps(str(path/'instructions.txt')),
                '-c', 'web_search="disabled"', '-c', 'project_doc_max_bytes=0']
        for feature in ['shell_tool', 'unified_exec', 'multi_agent', 'apps', 'hooks', 'remote_plugin',
                        'browser_use', 'computer_use', 'goals', 'skill_search', 'skill_mcp_dependency_install']:
            args += ['--disable', feature]
        args += ['-o', str(path/'answer.txt'), '-']
        result = subprocess.run(args, input=payload, text=True, cwd=directory, capture_output=True, timeout=600)
        if result.returncode or not (path/'answer.txt').exists():
            raise ValueError(f'Codex 调用失败（退出码 {result.returncode}）。请检查 codex login status、模型权限与客户端版本。')
        answer = (path/'answer.txt').read_text(encoding='utf-8').strip()
        if not answer:
            raise ValueError('模型返回空稿')
        return answer


def connect(path):
    path.parent.mkdir(parents=True, exist_ok=True)
    db = sqlite3.connect(path, timeout=10)
    db.row_factory = sqlite3.Row
    db.executescript("""
        CREATE TABLE IF NOT EXISTS policy (
            id INTEGER PRIMARY KEY, parent INTEGER, rule TEXT NOT NULL,
            evidence TEXT NOT NULL, active INTEGER DEFAULT 0);
        CREATE UNIQUE INDEX IF NOT EXISTS one_active ON policy(active) WHERE active=1;
        CREATE TABLE IF NOT EXISTS reading (
            id INTEGER PRIMARY KEY, kind TEXT NOT NULL, topic TEXT NOT NULL, topic_key TEXT NOT NULL,
            incumbent INTEGER, challenger INTEGER, swapped INTEGER NOT NULL, baseline TEXT NOT NULL,
            variant TEXT NOT NULL, trace TEXT NOT NULL, choice TEXT, reason TEXT);
    """)
    with db:
        db.execute("INSERT OR IGNORE INTO policy VALUES (1,NULL,?,'[]',1)", (INITIAL,))
    return db


def active(db):
    return db.execute('SELECT * FROM policy WHERE active=1').fetchone()


def current_candidate(db, num):
    row = db.execute('SELECT * FROM policy WHERE id=?', (num,)).fetchone()
    if not row or row['parent'] != active(db)['id']:
        raise ValueError('候选规则不存在，或其父版本已不再启用')
    return row


def read_pair(db, num):
    r = db.execute('SELECT * FROM reading WHERE id=?', (num,)).fetchone()
    if not r:
        raise ValueError('找不到这次读稿')
    return r


def choices(r):
    pair = (r['baseline'], r['variant'])
    return pair[::-1] if r['swapped'] else pair


def show(r):
    a, b = choices(r)
    print(f"读稿 #{r['id']} · {r['topic']}\n\n════ A ════\n{a}\n\n════ B ════\n{b}")


def write_pair(db, topic, candidate=None, call=generate):
    topic = topic.strip()
    key = topic_key(topic)
    if not key or len(topic) > 500:
        raise ValueError('题目需含文字，最多500个字符')
    policy = active(db)
    other = current_candidate(db, candidate) if candidate else None
    if other:
        if db.execute("SELECT 1 FROM reading WHERE kind='write' AND topic_key=?", (key,)).fetchone():
            raise ValueError('这个题目已经用于创作或收集偏好，请换一个留出题')
    elif db.execute("SELECT 1 FROM reading WHERE kind='trial' AND topic_key=?", (key,)).fetchone():
        raise ValueError('这是留出题，请用 trial 复测，或换一个创作题')
    draft = call(original(), '/猫meme ' + topic)
    source = {'题目': topic, '初稿': draft}
    note = call(PROMPTS['reader'], encode(source))

    def revise(rule):
        return call(PROMPTS['editor'], encode(dict(source, 编辑便条=note, 读者偏好=rule)))
    edited = revise(policy['rule'])
    left, right = (edited, revise(other['rule'])) if other else (draft, edited)
    trace = {'model': MODEL, 'effort': EFFORT, 'source_sha256': SOURCE_HASH, 'draft': draft, 'note': note,
             'prompts': {k: hashlib.sha256(v.encode()).hexdigest() for k,v in PROMPTS.items()},
             'calls': 4 if other else 3}
    with db:
        db.execute("BEGIN IMMEDIATE")
        if active(db)['id'] != policy['id']:
            raise ValueError('生成期间启用的规则已变，请重新运行')
        opposite = 'write' if other else 'trial'
        if db.execute('SELECT 1 FROM reading WHERE kind=? AND topic_key=?',(opposite,key)).fetchone():
            raise ValueError('题目已被另一组占用，请换题')
        cursor = db.execute('INSERT INTO reading(kind,topic,topic_key,incumbent,challenger,swapped,baseline,variant,trace) VALUES(?,?,?,?,?,?,?,?,?)',
                            ('trial' if other else 'write',topic,key,policy['id'],candidate,secrets.randbelow(2),left,right,encode(trace)))
    return read_pair(db, cursor.lastrowid)


def vote(db, num, choice, why):
    if choice not in ('A', 'B', 'tie') or not why.strip():
        raise ValueError('请选择 A、B 或 tie，并写一句理由')
    with db:
        if db.execute('UPDATE reading SET choice=?, reason=? WHERE id=? AND choice IS NULL',
                      (choice,why.strip(),num)).rowcount != 1:
            raise ValueError('记录不存在或已经投过票')
    r = read_pair(db,num)
    return winner(r)


def winner(r):
    if r['choice'] == 'tie':
        return 'tie'
    return 'challenger' if (r['choice']=='B') != bool(r['swapped']) else 'baseline'


def propose(db, call=generate):
    policy = active(db)
    rows = list(db.execute("SELECT * FROM reading WHERE kind='write' AND incumbent=? AND choice IS NOT NULL ORDER BY id DESC LIMIT 8",(policy['id'],)))
    if len({r['topic_key'] for r in rows}) < 2:
        raise ValueError('先在至少两个不同创作题上盲选并说明理由')
    evidence = [dict(题目=r['topic'], A=choices(r)[0], B=choices(r)[1], 选择=r['choice'], 理由=r['reason']) for r in rows]
    rule = call(PROMPTS['learner'], encode({'当前偏好':policy['rule'],'读稿':evidence}))
    with db:
        cur = db.execute('INSERT INTO policy(parent,rule,evidence) VALUES(?,?,?)',(policy['id'],rule,encode([r['id'] for r in rows])))
    return cur.lastrowid, rule


def report(db, num):
    rows = list(db.execute("SELECT * FROM reading WHERE kind='trial' AND challenger=? ORDER BY id",(num,)))
    topics = {}
    # Precommit to the first two runs per topic; extra retries cannot replace a loss.
    for r in rows:
        topics.setdefault(r['topic_key'], [])
        if len(topics[r['topic_key']]) < 2:
            topics[r['topic_key']].append(winner(r) if r['choice'] else 'pending')
    counted = [x for group in topics.values() for x in group]
    ready = len(topics)>=3 and all(len(g)==2 and 'pending' not in g for g in topics.values())
    wins = counted.count('challenger')
    return {'topics':len(topics),'wins':wins,'losses':counted.count('baseline'),'ties':counted.count('tie'),
            'pending':counted.count('pending'),'by_topic':topics,
            'eligible':ready and wins*3 >= len(counted)*2 and all('challenger' in g for g in topics.values())}


def promote(db, num):
    with db:
        db.execute('BEGIN IMMEDIATE')
        current_candidate(db,num)
        if not report(db,num)['eligible']:
            raise ValueError('还未通过留出题盲测，请查看 report')
        db.execute('UPDATE policy SET active=0 WHERE active=1')
        db.execute('UPDATE policy SET active=1 WHERE id=?',(num,))


def main():
    cli=argparse.ArgumentParser(description=__doc__)
    cli.add_argument('--db', type=Path, default=Path('.second-draft/lab.sqlite3'))
    commands=cli.add_subparsers(dest='cmd', required=True)
    commands.add_parser('demo',help='离线读一组示例')
    commands.add_parser('write',help='生成原版与二稿').add_argument('topic')
    for name in ('show','vote','trial','report','promote'):
        p=commands.add_parser(name);p.add_argument('id',type=int)
        if name=='vote':
            p.add_argument('choice',choices=['A','B','tie']);p.add_argument('--why',required=True)
        if name=='trial': p.add_argument('topic')
    commands.add_parser('propose',help='根据盲读反馈生成一条候选规则')
    commands.add_parser('status',help='查看规则版本和可重新打开的读稿编号')
    a=cli.parse_args()
    if a.cmd=='demo':
        print((ROOT/'examples/reading.md').read_text(encoding='utf-8'));return
    with contextlib.closing(connect(a.db)) as db:
        if a.cmd in ('write','trial'): show(write_pair(db,a.topic,getattr(a,'id',None)))
        elif a.cmd=='show': show(read_pair(db,a.id))
        elif a.cmd=='vote':
            result=vote(db,a.id,a.choice,a.why); r=read_pair(db,a.id)
            print('持平' if result=='tie' else ('二稿' if r['kind']=='write' else '候选规则')+'胜出' if result=='challenger' else ('原版' if r['kind']=='write' else '当前规则')+'胜出')
        elif a.cmd=='propose':
            num,rule=propose(db);print(f'候选规则 #{num}（尚未启用）\n{rule}')
        elif a.cmd=='report': print(json.dumps(report(db,a.id),ensure_ascii=False,indent=2))
        elif a.cmd=='promote': promote(db,a.id);print(f'已启用规则 #{a.id}')
        elif a.cmd=='status':
            for r in db.execute('SELECT * FROM policy ORDER BY id'):
                print('规则',r['id'],'启用' if r['active'] else '未启用',r['rule'])
            for r in db.execute('SELECT id,kind,topic,choice FROM reading ORDER BY id DESC LIMIT 20'):
                print('#%d %s %s · %s' % (r['id'],r['kind'],r['topic'],r['choice'] or '待盲读'))


if __name__=='__main__':
    try:
        main()
    except (ValueError, OSError, sqlite3.Error, subprocess.TimeoutExpired) as exc:
        sys.exit(str(exc))
