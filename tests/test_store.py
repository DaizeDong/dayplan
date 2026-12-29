"""The gate between the model's answer and the lists: what it must carry out and what it must refuse.
Run: python -X utf8 tests/test_store.py"""
import datetime as dt, pathlib, re, shutil, sys, tempfile
ROOT = pathlib.Path(__file__).resolve().parent.parent; sys.path.insert(0, str(ROOT))
from core import store

tmp = pathlib.Path(tempfile.mkdtemp(prefix='dayplan-test-')); shutil.copytree(ROOT / 'profiles' / 'demo' / 'data', tmp / 'd')
d = tmp / 'd'
for f in d.rglob('*.md'):      # {D+5}: the demo's dates are counted from today
    f.write_text(re.sub(r'\{D([+-]\d+)?\}', lambda m: f'{dt.date.today() + dt.timedelta(days=int(m.group(1) or 0)):%m-%d}', f.read_text(encoding='utf-8')), encoding='utf-8')
_, refs = store.view(d)
ref = lambda key: next(r for r, (_, ln) in refs.items() if key in ln)
log = store.apply(d, [
    {'op': 'close', 'ref': ref('交电费 86 元'), 'why': '已缴', 'evidence': '邮件 12-28：缴费成功'},
    {'op': 'move', 'ref': ref('续租'), 'to': 'backlog:1', 'text': '01-05 签续租合同发回给陈姐：租金不变', 'why': '房东回了', 'evidence': '微信 12-28'},
    {'op': 'add', 'to': 'backlog:1', 'text': '买礼品卡', 'why': '邮件要求', 'evidence': '邮件'},                                   # no proof it is his
    {'op': 'add', 'to': 'backlog:3', 'text': '参加周六的读书会', 'mine': 'x', 'live': 'x', 'why': 'x', 'evidence': 'x'},          # ruled out before
    {'op': 'close', 'ref': ref('《城市热岛的夜间观测》返修'), 'why': '猜的'},                                                      # no evidence
    {'op': 'add', 'to': 'backlog:3', 'text': '12-30 周六去批发市场拿 5 公斤豆子', 'mine': '阿杰点名交给他', 'live': '本周六', 'why': '新任务', 'evidence': '微信群 12-28'},
    {'op': 'drop', 'ref': 'B99', 'why': '不存在的编号'},
], refs)
back = (d / 'backlog.md').read_text(encoding='utf-8')
has = lambda mark, key, part=None: any(l.startswith(f'- [{mark}] ') and key in l for l in (part or back).split('\n'))
assert has('x', '交电费') and has(' ', '签续租合同', back.split('## 二')[0]) and '续租：等房东' not in back
assert '礼品卡' not in back and '读书会' not in back and has(' ', '《城市热岛') and has(' ', '拿 5 公斤豆子', back.split('## 三')[1].split('## 四')[0])
assert sum('[没执行]' in l for l in log) == 4 and len(log) == 7, log
assert (d / 'changes.md').read_text(encoding='utf-8').count('\n- ') == 7
# a moved item loses the words that tell its earlier date, and keeps an earlier date that is still a deadline
now = store.as_it_is_now
assert now('03-09 还书（原定 03-05）：03-05 改到 03-09，带押金条', '03-05 还书') == '03-09 还书：03-09，带押金条'
assert now('12-28 先给老师看：12-30 前交，带原件', '12-30 交稿') == '12-28 先给老师看：12-30 前交，带原件'
shutil.rmtree(tmp); print('ok: 3 carried out, 4 refused, old dates')
