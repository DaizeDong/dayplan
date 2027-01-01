"""What a judgment remembers, and when it speaks: python -X utf8 tests/test_judgment.py"""
import datetime as dt, json, pathlib, shutil, sys, tempfile

ROOT = pathlib.Path(__file__).resolve().parent.parent; sys.path.insert(0, str(ROOT))
from core import handoff, reconcile, runner
from core.threads import Threads, ahead

data = pathlib.Path(tempfile.mkdtemp(prefix='dayplan-test-')); today = dt.date.today()
day = lambda k: f'{today + dt.timedelta(days=k):%m-%d}'
backlog, asked = data / 'backlog.md', []


def judge(answer):
    """One pass with this answer instead of a model's. Returns (log, what is said)."""
    runner.ask = lambda prompt, cfg, home: ('## 清单' in prompt and asked.append(prompt), json.dumps(answer, ensure_ascii=False))[1]
    return reconcile.run(data, '新消息')[:2]


def add(ref, text): return {'op': 'add', 'ref': ref, 'to': 'backlog:1', 'text': text, 'mine': 'x', 'live': 'x', 'why': 'x', 'evidence': 'x'}


try:
    backlog.write_text(f'# 清单\n\n## 一、急\n- [ ] {day(9)} 签合同：寄回\n- [ ] 交电费\n\n## 二、等别人\n- [ ] 等快递\n', encoding='utf-8')

    # 1. half an arrangement waits as a loose lead, and joins the item when the other half comes
    judge({'read': [{'fact': f'{day(0)} 微信 老周：周六带身份证', 'refs': []}, {'fact': '合同就是老周说的租约', 'refs': ['B1'], 'names': ['租约']}],
           'ops': [{'op': 'close', 'ref': 'B2', 'why': 'x', 'evidence': '短信'}]})
    assert '又叫：租约' in reconcile.build(data, '', Threads(data), dt.datetime.now())[0]
    judge({'read': [{'fact': f'{day(0)} 短信 窗口：周六 10:00', 'refs': ['L1', 'N1']}], 'ops': [add('N1', f'{day(3)} 10:00 去办证'), {'op': 'update', 'ref': 'B1', 'text': f'{day(7)} 签合同', 'why': 'x', 'evidence': 'x'}]})
    t = Threads(data)
    assert len(t.of(f'{day(3)} 10:00 去办证')['facts']) == 2 and not t.loose and t.of(f'{day(7)} 签合同')['names'] == ['租约']

    # 2. what was closed is still shown for two weeks and can come back; a line reworded by hand keeps its story
    judge({'ops': [{'op': 'move', 'ref': 'C1', 'to': 'backlog:1', 'text': '重交电费', 'why': 'x', 'evidence': '短信'}]})
    assert 'C1. 交电费' in asked[-1] and '- [ ] 重交电费' in backlog.read_text(encoding='utf-8') and not Threads(data).closed()
    backlog.write_text(backlog.read_text(encoding='utf-8').replace('签合同', '签好合同'), encoding='utf-8')
    assert Threads(data).of(f'{day(7)} 签好合同')['names'] == ['租约']

    # 3. the model fills in fields, the code decides: now, with the plan of the next day, or not at all
    now = dt.datetime(2030, 3, 5, 12, 0); level = lambda told=(), later=(), **e: reconcile.worth({'mine': True, **e}, {'told': told, 'later': later}, now)
    assert level(by='03-06 11:00') == level(waiting=True) == level(loss=True, by='03-20') == level(by='03-05') == 'now'
    assert level(by='03-06') == level(by='03-09') == level() == 'later'
    assert level(waiting=True, knows=True) == level(waiting=True, private=True) == reconcile.worth({'by': '03-05'}, None, now) == ''
    assert level(['03-05 09:00 交表｜03-05'], by='03-05') == '' and level(later=['交表｜03-05'], by='03-05') == 'now' and level(later=['交表｜03-09'], by='03-09') == ''

    # 4. what is due is put before the model until the person was told once; a broken answer changes nothing
    judge({'ops': [add('N1', f'{day(0)} 还书')]}); before = backlog.read_text(encoding='utf-8')
    ref = next(r for r, (_, line) in reconcile.build(data, '', Threads(data), dt.datetime.now())[1].items() if '还书' in line)
    tell = {'tell': [{'ref': ref, 'say': '今天要还书', 'mine': True, 'by': day(0)}, {'ref': 'B9', 'say': '不归他', 'mine': False}]}
    due = lambda: asked[-1].split('## 快到期')[1].split('## ')[0]
    assert judge(tell)[1] == {'now': ['今天要还书'], 'later': [], 'agent': []} and ref in due()
    assert judge(tell)[1] == {'now': [], 'later': [], 'agent': []} and ref not in due()
    try: judge({'ops': 'x'}); raise SystemExit('a broken answer went through')
    except RuntimeError: assert backlog.read_text(encoding='utf-8') == before

    # 5. an agent is handed a step only when it is one of the four kinds, needs nothing from the person and says where it comes from,
    #    only up to the first act on the outside, and once
    step = lambda before=(), **e: handoff.step({'kind': 'read', 'do': '打开附件核对日期', 'from': '03-05 09:00 邮箱 老周', 'needs': '', **e}, {'handed': before}, now)
    assert step(do='打开附件核对日期，再提交申请') == step(do='打开附件核对日期并回复他') == step() == ('读', '打开附件核对日期', '03-05 09:00 邮箱 老周')
    assert not any((step(kind='send'), step(needs='付钱'), step(needs='只有他知道'), step(**{'from': ''}), step(do='回复老周说可以'), handoff.step({'kind': 'read', 'do': 'x', 'from': 'x'}, {}, now)))
    before = ['03-05 09:30｜读｜看附件｜03-05 邮箱 老周']
    assert not step(before) and step(before, kind='draft') and step(before, **{'from': '03-06 10:00 邮箱 老周'})
    # when the agent goes first, what this pass wrote on the person's list moves to the agent's, and the person is not told yet
    said = judge({'ops': [add('N1', '看来信')], 'hand': [{'ref': 'N1', 'kind': 'read', 'do': '打开来信看说的是谁', 'from': f'{day(0)} 邮箱 物业', 'needs': '', 'first': True}],
                  'tell': [{'ref': 'N1', 'say': '去看来信', 'mine': True, 'loss': True}]})[1]
    assert said['now'] == [] and '打开来信看说的是谁' in said['agent'][0] and '看来信' in (data / 'agent.md').read_text(encoding='utf-8') and '看来信' not in backlog.read_text(encoding='utf-8')
    # the days ahead: appointments and deadlines, overdue ones too, not what others do or what only begins then
    kept = backlog.read_text(encoding='utf-8')
    backlog.write_text(f'## 一、急\n- [ ] {day(2)} 14:00 看牙：带卡\n  - [ ] {day(1)} 前交表\n- [ ] {day(-1)} 还伞\n- [ ] {day(1)} 起每周四开会\n- [x] {day(1)} 办完的\n- [ ] {day(30)} 还早\n- [ ] 没日子\n\n## 二、等别人\n- [ ] {day(1)} 等回信\n', encoding='utf-8')
    assert [x[1:4] for x in ahead(data, 7)] == [('', True, '还伞'), ('', True, '交表'), ('14:00', False, '看牙')]; backlog.write_text(kept, encoding='utf-8')
    # what the person already had on their list stays there, also reworded; a clue that fits nothing is handed over to be looked up
    hand = lambda ref, do: {'ref': ref, 'kind': 'check', 'do': do, 'from': f'{day(0)} 短信 阿木', 'needs': '', 'first': True}
    said = judge({'ops': [{'op': 'update', 'ref': ref, 'text': f'{day(0)} 还书：带卡', 'why': 'x', 'evidence': 'x'}], 'hand': [hand(ref, '查几点关门')]})[1]
    assert '查几点关门' in said['agent'][0] and '还书：带卡' in backlog.read_text(encoding='utf-8')
    said = judge({'read': [{'fact': f'{day(0)} 短信 阿木：东西寄出了', 'refs': []}], 'hand': [hand('L1', '搜阿木，看寄的是什么')]})[1]
    assert '搜阿木' in said['agent'][0] and '东西寄出了' in said['agent'][0]
    print('ok: loose leads, other names, closed and back, edited by hand, when to speak, broken answer, what an agent is handed')
finally: shutil.rmtree(data, ignore_errors=True)
