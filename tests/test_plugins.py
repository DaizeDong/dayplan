"""The plug-in contracts, without a model or any account: python -X utf8 tests/test_plugins.py"""
import json, pathlib, shutil, sys, tempfile, time

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from core import plugins, ready, runner
from core.day import Days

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

    # 5. of a Claude Code window only what a person typed is read: no other session's message, no secret, no private line, no skipped window
    human, stamp = {'kind': 'human'}, '2030-01-02T03:04:05Z'
    row = lambda text, origin: json.dumps({'type': 'user', 'entrypoint': 'cli', 'timestamp': stamp, 'origin': origin, 'customTitle': 'garden', 'message': {'content': text}}, ensure_ascii=False)
    lines = [row('move the fence to Friday <note>hidden</note>', human), row('from an agent', {'kind': 'peer'}), row('password: hunter2hunter2', human), row('明天去医院', human)]
    (home / 'windows' / 'a').mkdir(parents=True); (home / 'windows' / 'a' / 'one.jsonl').write_text('\n'.join(lines), encoding='utf-8')
    windows = plugins.load('claude_sessions'); read = lambda **cfg: windows.collect(0, {'path': str(home / 'windows'), **cfg}, ctx)
    assert '我：move the fence to Friday' in read() and not any(x in read() for x in ('hidden', 'agent', 'hunter2', '医院')), read()
    assert read(skip='gard') == read(skip=['one']) == ''
    print('ok: source in own folder, program as source, refusal, runner chain, notifier, typed lines only')

    # a forwarded mail keeps what it passes on; a quoted reply is dropped
    import email
    gmail = plugins.load('gmail', home); said = lambda subject, body: gmail.own_text(email.message_from_string(f'Subject: {subject}\nContent-Type: text/plain\n\n'), body.encode())
    quoted = 'From: Chen <chen@example.com>\nDate: Monday\nSubject: Form\nTo: Lin\n\nDue on Friday.\n'
    assert 'Due on Friday' in said('Fwd: Form', 'FYI\n\n-- \nLin\n\n---------- Forwarded message ---------\n' + quoted) and said('Re: Form', 'Done.\n\n' + quoted) == 'Done.'

    # 5. looking back before acting: a gap counts only with a message that was shown; an item is looked up once, a private one never
    (home / 'sources' / 'old.py').write_text("def chats(*a): return [('chat', 'Chen', 2, 1893459600)]\n"
                                             "def search(words, chat, *a, **k): return [(900, 1893459600, 'chat Chen', 'Chen', 'the lamp comes on Friday')]\n", encoding='utf-8')
    (home / 'runners' / 'steps.py').write_text("import json\ndef ask(prompt, cfg):\n    if 'the lamp comes' not in prompt: return json.dumps({'look': [{'chat': 'chat「Chen」', 'days': 9}]})\n"
                                               "    return json.dumps({'can': True, 'need': [{'what': 'lamp', 'now': 'not here', 'next': '', 'from': [0]}, {'what': 'made up', 'from': [7]}]})\n", encoding='utf-8')
    cfg = {'data_dir': str(home / 'data'), 'sources': [{'id': 'old', 'use': 'old'}], 'runner': {'use': 'steps'}}
    days = Days.of(cfg); days.add('send the box'); days.add('私事')
    ready.run(home, cfg); got = days.plan()['items']
    assert [x['what'] for x in got[0]['look']['need']] == ['lamp'] and got[0]['look']['can'] is False and 'Chen' in got[0]['look']['need'][0]['proof'], got
    assert 'look' not in got[1] and not list(ready.due(days, time.time()))
finally: shutil.rmtree(home, ignore_errors=True)
