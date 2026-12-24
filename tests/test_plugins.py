"""The plug-in contracts, without a model or any account: python -X utf8 tests/test_plugins.py"""
import json, pathlib, shutil, sys, tempfile

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from core import plugins, runner

home = pathlib.Path(tempfile.mkdtemp(prefix='dayplan-test-'))
try:
    for kind in ('sources', 'runners'): (home / kind).mkdir()
    shutil.copy(ROOT / 'examples' / 'sources' / 'acme_tickets.py', home / 'sources')
    shutil.copy(ROOT / 'examples' / 'runners' / 'canned.py', home / 'runners')
    ctx = plugins.Ctx(home, {})

    # 1. a source in the person's own folder is found, and returns (text, mark)
    (home / 'tickets.json').write_text(json.dumps([{'id': 7, 'title': 'Printer on floor 2', 'assignee': 'lin', 'updated': 200, 'state': 'open'},
                                                   {'id': 8, 'title': 'Not mine', 'assignee': 'tang', 'updated': 300, 'state': 'open'}]), encoding='utf-8')
    src = plugins.load('acme_tickets', home)
    text, mark = src.collect(100, {'path': str(home / 'tickets.json'), 'me': 'lin'}, ctx)
    assert '#7 open' in text and 'Not mine' not in text and mark == 200, text
    assert src.collect(250, {'path': str(home / 'tickets.json'), 'me': 'lin'}, ctx) == ''

    # 2. a separate program as a source: rows come back as chat text; a refusal becomes one sentence
    cmd = plugins.load('command', home)
    prog = [sys.executable, str(ROOT / 'examples' / 'programs' / 'acme_chat.py')]
    text, mark = cmd.collect(0, {'argv': prog, 'export': str(ROOT / 'examples' / 'programs' / 'chat.jsonl'), 'me': 'lin'}, ctx)
    assert '## Chen' in text and '## 群 Coffee shop' in text and mark == 1893459600, text
    try: cmd.collect(0, {'argv': prog, 'export': str(home / 'missing.jsonl'), 'me': 'lin'}, ctx); raise AssertionError('no refusal')
    except RuntimeError as e: assert 'Export the chat' in str(e), e
    empty = [sys.executable, '-c', 'import json; print(json.dumps(dict(schema=1, ok=True, mark=0)))']
    assert cmd.collect(0, {'argv': empty}, ctx) == ('', 0.0)

    # 3. runners are tried in order: a broken one is skipped, the next one answers
    chain = [{'use': 'command', 'argv': ['dayplan-no-such-program']}, {'use': 'canned', 'answer': {'ops': [], 'news': 'ok'}}]
    assert runner.as_json(runner.ask('x', chain, home))['news'] == 'ok'
    try: runner.ask('x', [{'use': 'nobody'}], home); raise AssertionError('no error')
    except RuntimeError as e: assert 'nobody' in str(e)

    assert {'claude', 'codex', 'command', 'llmcall', 'canned'} <= set(plugins.available(home, 'runners'))

    # 4. a notifier that is a separate program gets the text; a failing one raises
    note = plugins.load('command', home, 'notifiers')
    prog = "import json,sys,pathlib; a=json.load(sys.stdin); pathlib.Path(a['config']['to']).write_text(a['text'], encoding='utf-8')"
    note.send('rent: sign the lease', {'argv': [sys.executable, '-c', prog], 'to': str(home / 'told.txt')}, ctx)
    assert (home / 'told.txt').read_text(encoding='utf-8') == 'rent: sign the lease'
    try: note.send('x', {'argv': [sys.executable, '-c', 'import sys; sys.exit(3)']}, ctx); raise AssertionError('no error')
    except RuntimeError as e: assert '3' in str(e)
    print('ok: source in own folder, program as source, refusal, runner chain, notifier')
finally: shutil.rmtree(home, ignore_errors=True)
