"""Progress: what every agent session is working on, as work packages and one-line news. Plain files in <home>/board/:

    tasks.json          {"<id>": {"group", "title", "owner", "state", "note", "link", "at"}}    written by `board task`
    feed.jsonl          {"at", "from", "text", "task"}                                          written by `board log` and `board task`
    remote-<name>.json  {"tried", "error", "at", "data"}                                        the last answer of each command in board.remote

Sessions on other machines cannot write here. Each entry of board.remote names a command that prints JSON; the panel
runs it on a timer and shows the result read only. docs/PANEL.md has the formats.
"""
import datetime as dt, hashlib, json, os, pathlib, re, subprocess, threading, time

from core.day import locked, read_text, save_text
from panel import board

STATES = ('todo', 'doing', 'review', 'blocked', 'owner', 'done')
WORDS = {'没开始': 'todo', '在做': 'doing', '等审': 'review', '卡住': 'blocked', '等你': 'owner', '完成': 'done', '做完': 'done'}
SHOWN, EVERY, STALE = 50, 120, 120      # news lines; seconds between two pulls; minutes until a thing counts as old
HAVE = ('have', 'estimate', 'not_applicable')


def now(): return dt.datetime.now().astimezone().isoformat(timespec='seconds')


def one_line(v): return re.sub(r'\s+', ' ', str(v or '')).strip()


def load(f):
    """A JSON object from a file, {} when there is none. A broken file raises: it must not be written over."""
    try: data = json.loads(read_text(f))
    except FileNotFoundError: return {}
    if not isinstance(data, dict): raise ValueError(f'{pathlib.Path(f).name} 不是一个 JSON 对象')
    return data


def save(f, data): save_text(f, json.dumps(data, ensure_ascii=False, indent=1))


def tell(home, who, text, task=''):
    board.append(home, 'feed.jsonl', {'at': now(), 'from': one_line(who), 'text': one_line(text), 'task': task})


def set_task(home, id, gone=False, **new):
    """Add a work package or change the given fields of one. A new state or note also goes to the news."""
    folder = pathlib.Path(home) / 'board'; folder.mkdir(parents=True, exist_ok=True); f = folder / 'tasks.json'
    new = {k: one_line(v) for k, v in new.items() if v is not None}
    with locked(folder):
        tasks = load(f); old = tasks.get(id)
        if gone:
            if not tasks.pop(id, None): raise ValueError(f'没有叫 {id} 的工作包')
            return save(f, tasks)
        if old is None and not (new.get('title') and new.get('group') and new.get('state')):
            raise ValueError(f'{id} 是新的工作包，要写 --group、--title 和 --state')
        t = {'group': '', 'title': '', 'owner': '', 'state': 'todo', 'note': '', 'link': '', **(old or {}), **new, 'at': now()}
        tasks[id] = t; save(f, tasks)
        if old is None or any(t[k] != old.get(k) for k in ('state', 'note')):
            tell(home, t['owner'] or '没写是谁', t['note'] or {v: k for k, v in WORDS.items()}[t['state']], id)


def log(home, who, text, task=None):
    """One line of news. With `task` it is also the latest word on that work package."""
    folder = pathlib.Path(home) / 'board'; folder.mkdir(parents=True, exist_ok=True)
    if not one_line(text): raise ValueError('还没写内容')
    with locked(folder):
        if task:
            tasks = load(folder / 'tasks.json')
            if task not in tasks: raise ValueError(f'没有叫 {task} 的工作包，先用 board task 加上')
            tasks[task].update(note=one_line(text), at=now()); save(folder / 'tasks.json', tasks)
        tell(home, who, text, task or '')


# other machines

def remotes(cfg): return [r for r in cfg.get('board', {}).get('remote', []) if isinstance(r, dict) and r.get('name') and r.get('command') and r.get('enabled', True)]


def cache(home, r): return pathlib.Path(home) / 'board' / f"remote-{hashlib.sha1(r['name'].encode()).hexdigest()[:8]}.json"


def rows_of(data): return [x for x in data.get('rows') or [] if isinstance(x, dict)] if isinstance(data, dict) else []


def pull(home, r):
    """Run one command and keep its answer. A failure keeps the last good answer and says what went wrong."""
    f = cache(home, r)
    try: got = load(f)
    except ValueError: got = {}
    got['tried'] = now(); before = got.get('data')
    try:
        p = subprocess.run(r['command'], stdin=subprocess.DEVNULL, capture_output=True, timeout=r.get('timeout', 40),
                           creationflags=0x08000000 if os.name == 'nt' else 0)      # no console window
        if p.returncode:
            said = p.stderr.decode('utf-8', 'replace').strip()
            raise ValueError('还没有进度文件' if 'No such file' in said else '拉取失败：' + (said.splitlines() or [f'退出码 {p.returncode}'])[-1][:160])
        data = json.loads(p.stdout.decode('utf-8-sig'))
        if not isinstance(data, dict): raise ValueError('拉回来的不是一个 JSON 对象')
        got.update(at=got['tried'], error='', data=data)
    except subprocess.TimeoutExpired: got['error'] = '拉取失败：超时'
    except json.JSONDecodeError: got['error'] = '拉回来的不是 JSON'
    except (ValueError, OSError) as e: got['error'] = str(e)
    f.parent.mkdir(parents=True, exist_ok=True)
    with locked(f.parent):
        save(f, got)
        if before and not got['error'] and r.get('kind') != 'score':      # what changed over there is news here
            word = lambda x: (one_line(x.get('status')), one_line(x.get('note')))
            old = {x.get('name'): word(x) for x in rows_of(before)}
            for x in rows_of(got['data']):
                if x.get('name') and old.get(x['name']) != word(x):
                    tell(home, x.get('owner') or r['name'], f"{x['name']}：" + '，'.join(filter(None, word(x))))


def watch(home, cfg):
    """Pull every remote on its own timer, for as long as the panel runs."""
    def loop(r):
        while True:
            try: pull(home, r)
            except Exception: pass      # a file held by another program; the next round tries again
            time.sleep(max(15, r.get('every', EVERY)))
    for r in remotes(cfg): threading.Thread(target=loop, args=(r,), daemon=True).start()


def score(data):
    """A score table as {head, sum, rows}: given like that, or counted from rows with an `items` object each."""
    if isinstance(data.get('head'), list) and isinstance(data.get('rows'), list):
        return {'head': data['head'], 'sum': data.get('sum') or [], 'rows': data['rows']}
    rows = [x for x in rows_of(data) if isinstance(x.get('items'), dict)]
    if not rows: return None
    keys = list(data.get('items') or rows[0]['items'])
    status = lambda x, k: (x['items'].get(k) or {}).get('status', 'missing')
    names = {'have': '有', 'estimate': '估算', 'not_applicable': '不适用', 'missing': '缺'}
    return {'head': ['', *keys], 'sum': ['齐了几条', *(f'{sum(status(x, k) in HAVE for x in rows)}/{len(rows)}' for k in keys)],
            'rows': [[str(x.get('name') or x.get('channel') or x.get('upstream') or ''), *(names.get(status(x, k), status(x, k)) for k in keys)] for x in rows]}


def view(home, cfg):
    """What the 进度 tab shows."""
    b, folder = cfg.get('board', {}), pathlib.Path(home) / 'board'
    limit = b.get('stale_minutes', STALE)
    out = {'tasks': [], 'feed': [], 'remotes': [], 'scores': [], 'error': ''}
    text = lambda t, k: one_line(t.get(k))
    try: mine = load(folder / 'tasks.json')
    except ValueError as e: mine, out['error'] = {}, f'tasks.json 读不出来：{e}'
    for id, t in mine.items():
        if isinstance(t, dict):
            out['tasks'].append({'id': id, **{k: text(t, k) for k in ('group', 'title', 'owner', 'state', 'note', 'link', 'at')}, 'stale': limit, 'source': ''})
    for r in remotes(cfg):
        try: got = load(cache(home, r))
        except ValueError: got = {}
        data = got.get('data') or {}; old = r.get('stale_minutes', limit)
        at = data.get('generated_at') or got.get('at') or ''
        out['remotes'].append({'name': r['name'], 'kind': r.get('kind', 'progress'), 'pulled': got.get('at') or '', 'made': at, 'stale': old,
                               'error': got.get('error', '') if got else '还没拉过'})
        if r.get('kind') == 'score':
            table = score(data)
            if table: out['scores'].append({'name': r['name'], **table})
            continue
        for n, x in enumerate(rows_of(data)):
            word = text(x, 'status') or text(x, 'state')
            out['tasks'].append({'id': f"{r['name']}:{n}", 'group': text(x, 'group') or r.get('group') or r['name'], 'title': text(x, 'name') or text(x, 'title'),
                                 'owner': text(x, 'owner'), 'state': WORDS.get(word, word), 'note': text(x, 'note'), 'link': text(x, 'pr') or text(x, 'link'),
                                 'at': text(x, 'at') or at, 'stale': old, 'source': r['name']})
    titles = {t['id']: t['title'] for t in out['tasks']}
    out['feed'] = [{'at': text(x, 'at'), 'from': text(x, 'from'), 'text': text(x, 'text'), 'task': titles.get(x.get('task'), '')}
                   for x in board.rows(home, 'feed.jsonl')[-SHOWN:][::-1]]
    return out
