"""The panel over a copy of the made-up profile: what it shows, what it changes, whom it refuses.
Run: python -X utf8 tests/test_panel.py"""
import contextlib, http.client, io, json, pathlib, shutil, sys, tempfile, threading, time
ROOT = pathlib.Path(__file__).resolve().parent.parent; sys.path.insert(0, str(ROOT))
from core import watch
from panel import board, progress, server

tmp = pathlib.Path(tempfile.mkdtemp(prefix='dayplan-test-')); home = tmp / 'demo'; shutil.copytree(ROOT / 'profiles' / 'demo', home)
cfg = {**json.loads((home / 'config.json').read_text(encoding='utf-8')), 'data_dir': str(home / 'data'), 'board': {'groups': [['店里', '^shop']]}}
srv = server.Server(0, home, cfg); port = srv.server_address[1]
threading.Thread(target=srv.serve_forever, daemon=True).start()


def ask(path, body=None, **headers):
    c = http.client.HTTPConnection('127.0.0.1', port, timeout=10)
    if body is None: c.request('GET', path, headers=headers)
    else: c.request('POST', path, json.dumps(body), {'Content-Type': 'application/json', 'X-Dayplan': '1', **headers})
    r = c.getresponse(); raw = r.read(); c.close()
    return r.status, json.loads(raw) if 'json' in r.headers['Content-Type'] else raw.decode('utf-8')


def run(*argv):
    out = io.StringIO()
    with contextlib.redirect_stdout(out): board.cli(list(argv), home, cfg)
    return out.getvalue().strip()


state = lambda: ask('/api/state')[1]
try:
    # reading
    assert ask('/api/ping') == (200, {'dayplan': True, 'home': server.tag_of(home)}) and server.running(port, home)
    assert not server.running(port, home / 'another person')      # a panel for another folder is not ours
    s = state()
    assert {'now', 'day', 'tomorrow', 'backlog', 'lists', 'news', 'changes', 'sources', 'board', 'money'} <= set(s) and not s['day']['exists']
    assert '<html' in ask('/')[1] and ask('/nope')[0] == 404 and ask('/../config.json')[0] == 404

    # today
    assert ask('/api/day', {'op': 'add', 'text': '买豆子：5 公斤', 'by': '9:30'})[0] == 200
    item = state()['day']['items'][0]
    assert (item['title'], item['detail'], item['by']) == ('买豆子', '5 公斤', '09:30'), item
    assert ask('/api/day', {'op': 'state', 'n': 1, 'state': 'done'})[0] == 200 and state()['day']['items'][0]['state'] == 'done'
    code, said = ask('/api/day', {'op': 'add', 'text': 'x', 'by': '25:00'})
    assert code == 400 and '25:00' in said['error'] and len(state()['day']['items']) == 1

    # a backlog line picked for today, then ticked: both sides follow
    line = next(i for sec in state()['backlog'] for i in sec['items'] if i['title'].startswith('续租'))
    assert not line['picked'] and ask('/api/backlog', {'op': 'pick', 'text': line['text']})[0] == 200
    assert next(i for sec in state()['backlog'] for i in sec['items'] if i['text'] == line['text'])['picked']
    assert ask('/api/backlog', {'op': 'tick', 'text': line['text']})[0] == 200
    assert f"- [x] {line['text']}" in (home / 'data' / 'backlog.md').read_text(encoding='utf-8')
    assert next(i for i in state()['day']['items'] if i['src'])['state'] == 'done'

    # news that came after the page was drawn is not thrown away with what the person read
    (home / 'news.md').write_text('- one\n- two\n', encoding='utf-8')
    ask('/api/news', {'op': 'read', 'text': '- one\n'}); assert state()['news'] == '- two\n'
    ask('/api/news', {'op': 'read'}); assert not (home / 'news.md').exists()

    # the board: an agent writes the sessions, the person leaves a request, an agent replies
    assert run('set', '--state', 'shop till=requires_action:laptop', '--state', 'paper=offline', '--note', 'shop till=pick a price', '--doing', 'prices=asking') == 'changed'
    assert run('set', '--state', 'paper=offline') == 'same'
    b = state()['board']
    assert b['waiting'] == ['shop till'] and [g['title'] for g in b['groups']] == ['店里', '其他'] and b['hub'] == [['prices', 'asking']]
    assert b['groups'][0]['sessions'] == [{'name': 'shop till', 'where': 'laptop', 'state': 'requires_action', 'note': 'pick a price'}]
    rid = ask('/api/say', {'to': 'shop till', 'text': '定 12 块'})[1]['id']
    assert json.loads(run('outbox'))['id'] == rid
    run('reply', '--id', rid, '--from', 'hub', '--text', '转过去了', '--state', 'routed')
    assert run('outbox') == '' and state()['board']['requests'][0]['replies'][0]['state'] == 'routed'
    try: run('wait', '--timeout', '0.1'); raise AssertionError('wait returned with nothing pending')
    except SystemExit as e: assert e.code == 3

    # progress: a session reports its own work package and a line of news
    assert run('task', '--id', 'beans', '--group', '店里', '--title', '换豆子', '--owner', 'shop till', '--state', 'doing') == 'ok'
    run('log', '--from', 'shop till', '--text', '样品到了', '--task', 'beans')
    p = state()['progress']; t = p['tasks'][0]
    assert (t['title'], t['state'], t['note']) == ('换豆子', 'doing', '样品到了') and p['feed'][0]['text'] == '样品到了' and len(p['feed']) == 2
    # asking the person: refused unless it says what is needed, what is suggested and by when; one click answers it and tells its session
    try: run('task', '--id', 'beans', '--state', 'owner'); raise AssertionError('an ask without a suggestion was taken')
    except SystemExit as e: assert '--suggest' in str(e) and state()['progress']['tasks'][0]['state'] == 'doing'
    run('task', '--id', 'beans', '--state', 'owner', '--need', 'nod', '--suggest', '换成深烘', '--by', '2099-01-02 22:00')
    assert json.loads(run('asks'))['suggest'] == '换成深烘' and run('asks', '--due') == '' and ask('/api/ask', {'id': 'beans', 'say': 'yes'})[0] == 200
    t = state()['progress']['tasks'][0]
    assert (t['state'], t['answer']) == ('doing', '照建议办') and 'beans' in json.loads(run('outbox'))['text'] and run('asks') == ''
    # another machine: what its command prints is shown read only, and a failure keeps the last answer and says so
    far = home / 'far.json'; far.write_text(json.dumps({'generated_at': '2030-01-02T00:00:00Z', 'rows': [{'name': '修门', 'owner': 'far', 'status': '等审', 'pr': 'shop #1', 'note': ''}]}), encoding='utf-8')
    cfg['board']['remote'] = [{'name': '远处', 'command': [sys.executable, '-c', 'import sys; print(open(sys.argv[1]).read())', str(far)]}]
    progress.pull(home, cfg['board']['remote'][0]); t = state()['progress']['tasks'][1]
    assert (t['title'], t['state'], t['source']) == ('修门', 'review', '远处')
    far.unlink(); progress.pull(home, cfg['board']['remote'][0]); p = state()['progress']
    assert p['tasks'][1]['title'] == '修门' and p['remotes'][0]['error'] == '还没有进度文件'

    # a watch: it wakes its own session with the other person's words, once, and not while that person is still writing
    (home / 'sources').mkdir(exist_ok=True); door = home / 'door.json'
    (home / 'sources' / 'door.py').write_text("import json\nTITLE = NEEDS = 'x'\ndef collect(since, cfg, ctx): return ''\n"
                                              "def newer(since, cfg, ctx, who): return [tuple(r) for r in json.load(open(cfg['file'], encoding='utf-8')) if r[2] > since and who in r[1]]\n", encoding='utf-8')
    cfg['sources'] = [{'id': 'door', 'use': 'door', 'file': str(door)}]; t = time.time()
    wait = lambda *a: watch.cli(['add', '--id', 'beans', '--source', 'door', '--who', 'Ana', '--then', '下单', '--to', 'shop till', '--until', '2099-01-02 22:00', *a], home, cfg)
    with contextlib.redirect_stdout(io.StringIO()): wait()
    change = lambda **new: watch.change(home, lambda all_: all_['beans'].update(new))
    change(since=t - 900); door.write_text(json.dumps([['dm', 'Ana', t - 800, True, 'me', '有货吗'], ['dm', 'Ana', t - 5, False, 'Ana', '有']]), encoding='utf-8')
    assert watch.check(home, cfg) == [] and state()['progress']['watches'][0]['then'] == '下单'
    door.write_text(json.dumps([['dm', 'Ana', t - 800, True, 'me', '有货吗'], ['dm', 'Ana', t - 100, False, 'Ana', '有，12 块']]), encoding='utf-8')
    assert len(watch.check(home, cfg)) == 1 and watch.check(home, cfg) == [] and state()['progress']['watches'] == []
    hit = json.loads(run('outbox', '--to', 'shop till').splitlines()[-1])
    assert hit['kind'] == 'watch' and '有，12 块' in hit['text'] and '下单' in hit['text'] and hit['id'] not in run('outbox')      # the hub does not get it as well
    with contextlib.redirect_stdout(io.StringIO()): wait()
    change(until=t - 1); assert '到点了还没等到' in watch.check(home, cfg)[0]
    with contextlib.redirect_stdout(io.StringIO()): watch.cli(['add', '--id', 'beans', '--then', '开门', '--until', '2099-01-02 22:00'], home, cfg)
    assert watch.check(home, cfg) == []; change(until=t - 1); assert '开门' in watch.check(home, cfg)[0]      # only the time

    # who is refused
    assert ask('/api/state', Host='evil.example')[0] == 403 and ask('/', Host=f'evil.example:{port}')[0] == 403
    assert ask('/api/day', {'op': 'rest', 'on': True}, **{'X-Dayplan': ''})[0] == 403
    assert ask('/api/day', {'op': 'rest', 'on': True}, **{'Content-Type': 'text/plain'})[0] == 403 and not state()['day']['rest']
    # what the review found: an empty item is refused, a reworded backlog line keeps its link, a bad board file leaves the plan up
    assert ask('/api/day', {'op': 'add', 'text': '  '})[0] == 400
    from core import store
    days = server.Days.of(cfg); line = next(t for _, _, done, t in days.backlog() if not done)
    assert ask('/api/backlog', {'op': 'pick', 'text': line})[0] == 200
    listing, refs = store.view(home / 'data'); ref = next(k for k, v in refs.items() if v[1].endswith(line))
    store.apply(home / 'data', [{'op': 'update', 'ref': ref, 'text': line + '（改过）', 'why': 'w', 'evidence': 'e'}], refs)
    item = next(i for i in state()['day']['items'] if i['src'] == line + '（改过）')
    assert ask('/api/day', {'op': 'state', 'n': item['n'], 'state': 'done'})[0] == 200
    assert any(done and t == line + '（改过）' for _, _, done, t in days.backlog())
    (home / 'board' / 'sessions.json').write_text('{"sessions": [{"where": "x"}, 7, {"name": "shop-ok", "state": 5}]}', encoding='utf-8')
    s = state(); assert s['day']['exists'] and [g['sessions'][0]['name'] for g in s['board']['groups']] == ['shop-ok']
    (home / 'money').mkdir(); (home / 'money' / 'owners.json').write_text('[{"owner": "mine"}]', encoding='utf-8')      # a bad rule file leaves the plan up too
    s = state(); assert s['day']['exists'] and 'owners.json' in s['money']['error']
    print('ok: today, backlog, news, board, asks, watches, refusals, review fixes, money')
finally: srv.shutdown(); srv.server_close(); shutil.rmtree(tmp, ignore_errors=True)
