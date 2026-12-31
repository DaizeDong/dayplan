"""The board: how agent sessions and the person meet. Plain files in <home>/board/, so any agent that can run a
command can take part. One session, the hub, keeps the first two current; docs/PANEL.md has the whole contract.

    sessions.json   {"stamp", "sessions": [{"name", "where", "state"}]}     what runs where
    hub.json        {"doing": [["what", "now"]], "notes": {"<session>": "one line"}}
    outbox.jsonl    {"id", "at", "to", "text"}                              written by the panel, one request per line;
                    with "kind": "watch" it is something a session waited for (core/watch.py), not the person's word
    replies.jsonl   {"at", "re", "from", "text", "state"}                   written by agents, state routed or answered
"""
import argparse, collections, datetime as dt, json, pathlib, re, secrets, sys, time

from core.day import save_text

HELD = 600      # seconds a watch waits for its own session before the hub gets it
RANK = {'requires_action': 0, 'working': 1, 'shell': 1, 'idle': 2, 'offline': 4}      # anything unknown sits before offline
SHOWN = 30


def read(home, name):
    try: data = json.loads((pathlib.Path(home) / 'board' / name).read_text(encoding='utf-8'))
    except (FileNotFoundError, ValueError): return {}
    return data if isinstance(data, dict) else {}


def write(home, name, data): save_text(pathlib.Path(home) / 'board' / name, json.dumps(data, ensure_ascii=False, indent=1))


def rows(home, name):
    """The objects of a .jsonl file. A line that is still being written is skipped; the next read has it."""
    out = []
    try: text = (pathlib.Path(home) / 'board' / name).read_text(encoding='utf-8')
    except FileNotFoundError: return out
    for ln in text.splitlines():
        try: row = json.loads(ln)
        except ValueError: continue
        if isinstance(row, dict): out.append(row)
    return out


def append(home, name, row):
    f = pathlib.Path(home) / 'board' / name; f.parent.mkdir(parents=True, exist_ok=True)
    with open(f, 'a', encoding='utf-8', newline='\n') as out: out.write(json.dumps(row, ensure_ascii=False) + '\n')


def stamp(): return f'{dt.datetime.now():%Y-%m-%d %H:%M}'


def say(home, to, text, **more):
    """Leave a request for a session, or for the hub. Returns its id."""
    now = dt.datetime.now().replace(microsecond=0)
    row = {'id': f'{now:%m%d-%H%M%S}-{secrets.token_hex(2)}', 'at': now.isoformat(), 'to': to, 'text': text, **more}
    append(home, 'outbox.jsonl', row)
    return row['id']


def requests(home):
    """Every request with its replies, oldest first."""
    by = collections.defaultdict(list)
    for r in rows(home, 'replies.jsonl'): by[r.get('re')].append(r)
    return [{**q, 'replies': by[q['id']]} for q in rows(home, 'outbox.jsonl') if q.get('id')]


def pending(home, to=None):
    """Requests nobody has replied to: those for one session, or all but the watches whose own session may still take them."""
    late = (dt.datetime.now() - dt.timedelta(seconds=HELD)).isoformat()
    return [q for q in requests(home) if not q.pop('replies') and
            (q['to'] == to if to else q.get('kind') != 'watch' or q['to'] == 'hub' or q['at'] < late)]


def board_state(home, cfg):
    """What the panel shows."""
    data, hub = read(home, 'sessions.json'), read(home, 'hub.json')
    notes = hub.get('notes') if isinstance(hub.get('notes'), dict) else {}
    sessions = [s for s in data.get('sessions') or [] if isinstance(s, dict) and isinstance(s.get('name'), str) and s['name']]      # agents write this file
    rules = []
    for title, rx in cfg.get('board', {}).get('groups', []):
        try: rules.append((title, re.compile(rx)))
        except re.error: continue      # one mistyped pattern in config.json must not hide every session
    groups = {title: [] for title, _ in rules}; groups.setdefault('其他', [])
    for s in sessions:
        title = next((t for t, rx in rules if rx.search(s['name'])), '其他')
        groups[title].append({'name': s['name'], 'where': s.get('where', ''), 'state': s.get('state', ''), 'note': notes.get(s['name'], '')})
    count = lambda ss: dict(collections.Counter(s.get('state', '') for s in ss))
    return {'stamp': data.get('stamp', ''), 'counts': count(sessions),
            'waiting': [s['name'] for s in sessions if s.get('state') == 'requires_action'],
            'groups': [{'title': t, 'counts': count(ss), 'sessions': sorted(ss, key=lambda s: RANK.get(s['state'], 3) if isinstance(s['state'], str) else 3)}
                       for t, ss in groups.items() if ss],
            'hub': hub.get('doing', []), 'requests': requests(home)[::-1][:SHOWN]}


def pair(text):
    """'name=value' from the command line."""
    name, eq, value = text.partition('=')
    if not eq or not name.strip(): raise argparse.ArgumentTypeError(f'写成 名字=内容：{text}')
    return name.strip(), value.strip()


def change(home, o):
    """`board set`: change a few things and leave the rest. Returns whether anything but the stamp is different."""
    data, hub = read(home, 'sessions.json'), read(home, 'hub.json')
    ss, notes = data.setdefault('sessions', []), hub.setdefault('notes', {})
    before = json.dumps([ss, hub], sort_keys=True)
    for name, value in o.state:
        state, colon, where = value.partition(':')
        hit = next((s for s in ss if s['name'] == name), None)
        if not hit: hit = {'name': name, 'where': ''}; ss.append(hit)
        hit['state'] = state.strip()
        if colon: hit['where'] = where.strip()
    for name, text in o.note:
        if text: notes[name] = text
        else: notes.pop(name, None)
    for name in o.gone: notes.pop(name, None)
    data['sessions'] = [s for s in ss if s['name'] not in o.gone]
    if o.doing: hub['doing'] = [list(p) for p in o.doing]
    changed = json.dumps([data['sessions'], hub], sort_keys=True) != before
    if changed: write(home, 'hub.json', hub)
    if changed or o.stamp:
        data['stamp'] = o.stamp or stamp(); write(home, 'sessions.json', data)
    return changed


def replace(home, text, when):
    """`board import`: the whole session list, one `name | where | state` per line."""
    got = []
    for ln in text.lstrip('\ufeff').splitlines():
        if not ln.strip(): continue
        parts = [p.strip() for p in ln.rsplit('|', 2)]
        if len(parts) != 3 or not parts[0]: raise SystemExit(f'这一行不是「名字 | 在哪 | 状态」，列表没有动：{ln}')
        got.append(dict(zip(('name', 'where', 'state'), parts)))
    if not got: raise SystemExit('一行都没读到，列表没有动')
    write(home, 'sessions.json', {'stamp': when or stamp(), 'sessions': got})
    return len(got)


def cli(argv, home, cfg):
    """`dayplan.py board <verb>`: what an agent runs."""
    from panel import progress      # here, because it builds on this module
    ap = argparse.ArgumentParser(prog='dayplan.py board'); sub = ap.add_subparsers(dest='verb', required=True)
    a = sub.add_parser('set', help='change a few things'); a.add_argument('--stamp', help='when the sessions were looked at; default now')
    a.add_argument('--state', type=pair, action='append', default=[], metavar='NAME=STATE[:WHERE]')
    a.add_argument('--note', type=pair, action='append', default=[], metavar='NAME=TEXT', help='empty text removes the note')
    a.add_argument('--doing', type=pair, action='append', default=[], metavar='WHAT=NOW', help='replaces all rows of the hub')
    a.add_argument('--gone', action='append', default=[], metavar='NAME')
    sub.add_parser('import', help='replace the session list with `name | where | state` lines from standard input').add_argument('--stamp')
    a = sub.add_parser('outbox', help='requests nobody has replied to, one JSON object per line'); a.add_argument('--to', metavar='NAME', help='only those for this session')
    a = sub.add_parser('wait', help='block until a request is pending, print it and exit: lets a session sleep instead of polling'); a.add_argument('--to', metavar='NAME', help='only those for this session')
    a.add_argument('--timeout', type=float, help='seconds; exit code 3 when nothing came')
    a = sub.add_parser('reply', help='answer a request, or say where it went')
    a.add_argument('--id', required=True); a.add_argument('--from', required=True, dest='who'); a.add_argument('--text', required=True)
    a.add_argument('--state', choices=('routed', 'answered'), default='answered')
    a = sub.add_parser('task', help='add a work package to the progress tab, or change the given fields of one'); a.add_argument('--id', required=True)
    for k in ('group', 'title', 'owner', 'note', 'link'): a.add_argument('--' + k)
    a.add_argument('--state', choices=progress.STATES); a.add_argument('--gone', action='store_true', help='remove it')
    a.add_argument('--need', choices=progress.NEEDS, help='with --state owner: a yes or no from the person, or where something can be found')
    a.add_argument('--suggest', help='what you would do; it is done when the person says nothing by --by')
    a.add_argument('--by', help='"12-26 22:00": when you go ahead'); a.add_argument('--tried', help='where you looked, for --need source')
    a.add_argument('--silent', choices=('go', 'wait'), help='wait: never go ahead without the person (money, no way back, sent to others)')
    a = sub.add_parser('asks', help='asks nobody has answered, one JSON object per line'); a.add_argument('--due', action='store_true', help='only those whose time has come: go ahead as suggested')
    a = sub.add_parser('log', help='one line of news for the progress tab')
    a.add_argument('--from', required=True, dest='who'); a.add_argument('--text', required=True); a.add_argument('--task', help='also the latest word on this work package')
    sub.add_parser('show', help='a short summary')
    o = ap.parse_args(argv)
    if o.verb == 'set': print('changed' if change(home, o) else 'same')
    elif o.verb in ('task', 'log'):
        try:
            if o.verb == 'log': progress.log(home, o.who, o.text, o.task)
            else: progress.set_task(home, o.id.strip(), o.gone, **{k: getattr(o, k) for k in ('group', 'title', 'owner', 'state', 'note', 'link', *progress.ASK)})
        except (ValueError, TimeoutError) as e: raise SystemExit(str(e))
        print('ok')
    elif o.verb == 'asks':
        try: found = progress.asks(home, o.due)
        except ValueError as e: raise SystemExit(str(e))
        for q in found: print(json.dumps(q, ensure_ascii=False))
    elif o.verb == 'import': print(f'{replace(home, sys.stdin.read(), o.stamp)} 个会话')
    elif o.verb == 'outbox':
        for q in pending(home, o.to): print(json.dumps(q, ensure_ascii=False))
    elif o.verb == 'wait':
        end = time.time() + o.timeout if o.timeout else None
        while True:
            found = pending(home, o.to)
            if found: break
            if end and time.time() > end: raise SystemExit(3)
            time.sleep(1)
        for q in found: print(json.dumps(q, ensure_ascii=False))
    elif o.verb == 'reply':
        if not any(q['id'] == o.id for q in requests(home)): raise SystemExit(f'没有编号是 {o.id} 的留言')
        append(home, 'replies.jsonl', {'at': dt.datetime.now().replace(microsecond=0).isoformat(), 're': o.id, 'from': o.who, 'text': o.text, 'state': o.state})
        print('ok')
    else:
        b = board_state(home, cfg)
        print(f"看于 {b['stamp'] or '从未'}  " + '  '.join(f'{k or "?"} {n}' for k, n in b['counts'].items()))
        for name in b['waiting']: print(f'等本人：{name}')
        for what, now in b['hub']: print(f'中枢：{what}：{now}')
        print(f"没人回的留言：{sum(not q['replies'] for q in requests(home))}")
