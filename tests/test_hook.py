"""What the Claude Code hook says and when it stays silent: python -X utf8 tests/test_hook.py"""
import datetime as dt, io, json, os, pathlib, shutil, sys, tempfile

ROOT = pathlib.Path(__file__).resolve().parent.parent; sys.path.insert(0, str(ROOT))
from core.day import Days
from hooks import claude_code

os.environ['DAYPLAN_TEST'] = '1'      # no background sync
tmp = pathlib.Path(tempfile.mkdtemp(prefix='dayplan-test-')); home = tmp / 'demo'
clock = dt.datetime(2030, 1, 2, 12, 0)
Days.now = lambda self: clock


def prompt(session='a', **more):
    """One prompt through the hook: (what the person sees, what the session is told), or None when it is silent."""
    old = sys.stdin, sys.stdout
    sys.stdin = io.TextIOWrapper(io.BytesIO(json.dumps({'session_id': session, 'prompt': '你好', **more}, ensure_ascii=False).encode('utf-8')), encoding='utf-8')
    sys.stdout = io.TextIOWrapper(io.BytesIO(), encoding='utf-8')
    try: claude_code.main([], home, cfg); raw = sys.stdout.buffer.getvalue()
    finally: sys.stdin, sys.stdout = old
    if not raw: return None
    out = json.loads(raw)
    return out.get('systemMessage'), out['hookSpecificOutput']['additionalContext']


try:
    shutil.copytree(ROOT / 'profiles' / 'demo', home)
    cfg = {'data_dir': str(home / 'data'), 'not_typed': ['心跳']}; days = Days.of(cfg); news, later = home / 'news.md', home / 'later.md'

    # 1. no plan: it asks, with commands that carry the real paths; a turn nobody typed is left alone
    shown, text = prompt()
    assert '还没定计划' in shown and f'--home "{home.resolve().as_posix()}" day add' in text and 'backlog.md' in text, text
    assert prompt(agent_id='x') is None and prompt(prompt='<task-notification>done') is None

    # 1b. one at a time: the next one due, not the one whose time has passed; what is being done goes first
    one, plan = Days(home / 'data', 4, True), {'day': '2030-01-02', 'items': [
        {'n': 1, 'text': 'a', 'by': '11:00', 'state': 'open'}, {'n': 2, 'text': 'b', 'by': '18:00', 'state': 'open'}, {'n': 3, 'text': 'c', 'state': 'done'}]}
    assert [i['n'] for i in one.shown(plan)] == [2, 3] and [i['n'] for i in days.shown(plan)] == [1, 2, 3]
    plan['items'][0]['state'] = 'doing'
    assert [i['n'] for i in one.shown(plan)] == [1, 3]

    # 2. a plan: named once an hour per session, sooner when something became late
    days.add('交电费', by='18:00', done_when='看到缴费成功'); days.add('回邮件', by='13:00')
    shown, text = prompt()
    assert '交电费（18:00 前），做到「看到缴费成功」算完成' in shown and '回邮件' in shown and '已经过了时间' not in text, text
    assert prompt() is None and prompt('b') is not None
    clock = dt.datetime(2030, 1, 2, 13, 5)
    assert '已经过了时间的：回邮件。' in prompt()[1] and prompt() is None

    # 3. news is handed on once, even when there is nothing else to say; the rest waits for the first prompt of the next day
    news.write_text('- 01-02 13:00 房租单到了\n', encoding='utf-8'); later.write_text('- 01-02 13:00 选窗帘\n', encoding='utf-8')
    assert all(prompt('z', prompt=p) is None for p in ('Another Claude session sent a message:\n<cross-session-message>', '心跳：自动')) and news.exists()      # nobody typed it
    shown, text = prompt()
    assert shown is None and '房租单到了' in text and not news.exists() and later.exists() and prompt() is None
    clock = dt.datetime(2030, 1, 3, 12, 0); text = prompt()[1]; clock = dt.datetime(2030, 1, 2, 13, 5)
    assert '选窗帘' in text and not later.exists()

    # 4. what is being done is quiet for 8 hours; an unreadable plan lets the prompt through and keeps the news
    days.set_state(1, 'doing'); days.set_state(2, 'doing')
    clock = dt.datetime(2030, 1, 2, 20, 0); assert prompt() is None
    clock = dt.datetime(2030, 1, 2, 22, 0); assert prompt() is not None
    news.write_text('- x\n', encoding='utf-8'); days.file(days.today()).write_text('{', encoding='utf-8')
    err, sys.stderr = sys.stderr, io.StringIO()
    try: assert prompt('c') is None and news.exists() and sys.stderr.getvalue().count('\n') == 1
    finally: sys.stderr = err

    # 5. off silences everything
    (home / 'state.json').write_text('{"off": true}', encoding='utf-8'); days.file(days.today()).unlink()
    assert prompt() is None and news.exists()
    print('ok: ask, remind once, late, not typed, news once, doing, broken plan, off')
finally: shutil.rmtree(tmp, ignore_errors=True)
