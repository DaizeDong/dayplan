"""The local panel: one page with today's plan, every list, the agent sessions, the money ledger and the news.

    python -X utf8 dayplan.py --home <your folder> panel [--open] [--port N]

It shows private lists, so it listens on 127.0.0.1 only and there is no option for anything else. Two checks keep
other web pages in the person's browser out: the Host header must be this address (a foreign name that resolves to
127.0.0.1 is refused), and a change needs the X-Dayplan header with a JSON body, which a page from another site
cannot send without a permission this server never gives.
"""
import hashlib, argparse, datetime as dt, http.client, http.server, json, os, pathlib, re, shutil, socket, subprocess, sys, threading, webbrowser

from core.day import STATES, WEEK, Days, save_text
from money import ledger
from overlay import switch
from core import watch
from panel import board, progress

HERE = pathlib.Path(__file__).resolve().parent
PAGES = {'/': 'index.html', '/index.html': 'index.html'}      # the only files served; a request path is never joined to a folder
LISTS = {'agent': 'agent.md', 'agenda': 'agenda.md', 'someday': 'someday.md', 'hold': 'hold.md', 'ruled_out': 'ruled-out.md'}
LINE = re.compile(r'^\s*- (?:\[ \] )?(?!\[x\] )(.+?)\s*$')
CHANGES, BODY_MAX = 15, 65536
CSP = ("default-src 'none'; style-src 'unsafe-inline'; script-src 'unsafe-inline'; connect-src 'self'; img-src data:; "
       "base-uri 'none'; form-action 'none'; frame-ancestors 'none'")


def text_of(p):
    try: return p.read_text(encoding='utf-8')
    except FileNotFoundError: return ''


def json_of(p):
    try: return json.loads(text_of(p) or '{}')
    except ValueError: return {}


def split(text):
    title, _, detail = text.partition('：')
    return {'text': text, 'title': title.strip(), 'detail': detail.strip()}


def clock(by):
    """'9:30', '930' or '22：00' as HH:MM; None when empty."""
    by = str(by or '').strip()
    if not by: return None
    m = re.fullmatch(r'(\d{1,2})[:：]?(\d{2})', by)
    if not m or int(m[1]) > 23 or int(m[2]) > 59: raise ValueError(f'时间写成 22:00 这样，「{by}」看不懂')
    return f'{int(m[1]):02d}:{m[2]}'


def need(body, key='text'):
    """A text field of a request, on one line, never empty."""
    v = re.sub(r'\s+', ' ', str(body.get(key) or '')).strip()
    if not v: raise ValueError('还没写内容')
    return v


class Panel:
    """What the page reads and does. Changes take turns: two of them must not read the same plan and each write its own."""

    def __init__(self, home, cfg):
        self.home, self.cfg, self.days, self.lock = pathlib.Path(home), cfg, Days.of(cfg), threading.Lock()
        m = re.search(r'^version = "(.+?)"', text_of(HERE.parent / 'pyproject.toml'), re.M)
        self.version = m[1] if m else ''
        self.tag = tag_of(self.home)

    def board(self):
        """The board, or an empty one that says what is wrong: a bad file written by an agent must not take the plan down with it."""
        try: return board.board_state(self.home, self.cfg)
        except Exception as e:
            return {'stamp': '', 'counts': {}, 'waiting': [], 'groups': [], 'hub': [], 'requests': [], 'error': f'会话数据读不出来：{type(e).__name__} {str(e)[:80]}'}

    def progress(self):
        try: return {**progress.view(self.home, self.cfg), 'watches': watch.view(self.home)}
        except Exception as e:
            return {'tasks': [], 'feed': [], 'remotes': [], 'scores': [], 'watches': [], 'error': f'进度读不出来：{type(e).__name__} {str(e)[:120]}'}

    def money(self, now):
        """The money tab, or an empty one that says what is wrong: a bad rule file must not take the plan down with it."""
        try: return ledger.view(self.home, now.replace(tzinfo=None))
        except Exception as e:
            return {'month': '', 'entries': 0, 'last': None, 'balances': [], 'months': {}, 'upcoming': [], 'pulls': [], 'error': f'账本读不出来：{type(e).__name__} {str(e)[:120]}'}

    def day(self, d, now):
        plan = self.days.load(d); items = []
        dropped = [i for i in (plan or {}).get('items', []) if i['state'] == 'dropped']
        for i in (self.days.ordered(plan) + dropped if plan else []):
            due, live = self.days.due(d, i.get('by')), i['state'] in ('open', 'doing')
            items.append({'n': i['n'], **split(i['text']), 'by': i.get('by'), 'due': due and due.isoformat(), 'late': bool(live and due and due < now),
                          'left_minutes': int((due - now).total_seconds() // 60) if live and due else None,
                          'done_when': i.get('done_when'), 'state': i['state'], 'src': i.get('src')})
        return {'day': str(d), 'weekday': '周' + WEEK[d.weekday()], 'exists': plan is not None, 'rest': bool((plan or {}).get('rest')), 'items': items}

    def state(self):
        now, d, root = self.days.now(), self.days.today(), self.days.root
        today, sections = self.day(d, now), {}
        picked = {i['src'] for i in today['items'] if i['src'] and i['state'] != 'dropped'}
        for sec, sub, done, text in self.days.backlog():
            sections.setdefault(sec, []).append({**split(text), 'sub': sub, 'done': done, 'picked': text in picked})
        lines = lambda name: [m[1] for m in map(LINE.match, text_of(root / name).splitlines()) if m]
        marks, problems = json_of(self.home / 'collect.json'), json_of(self.home / 'problems.json')
        when = lambda t: dt.datetime.fromtimestamp(t).isoformat(timespec='seconds') if t else None
        return {'now': now.isoformat(), 'day': today, 'day_start': self.days.start, 'tomorrow': self.day(d + dt.timedelta(days=1), now),
                'backlog': [{'section': s, 'items': its} for s, its in sections.items()],
                'lists': {k: lines(f) for k, f in LISTS.items()},
                'news': text_of(self.home / 'news.md'), 'changes': lines('changes.md')[:CHANGES],
                'sources': [{'id': s['id'], 'title': s.get('title') or s['id'], 'use': s['use'], 'last': when(marks.get(s['id'])),
                             'problem': problems.get(s['id'], '').split('：', 1)[-1]} for s in self.cfg.get('sources', []) if s.get('enabled', True)],
                'board': self.board(), 'progress': self.progress(), 'money': self.money(now), 'version': self.version,
                'overlay': switch.is_open(self.home) if switch.WIN else None,
                'page': hashlib.sha1((HERE / 'web' / 'index.html').read_bytes()).hexdigest()[:8]}

    # changes, one method per address
    def do_day(self, b):
        op = b.get('op')
        if op == 'add': self.days.add(need(b), clock(b.get('by')), str(b.get('done_when') or '').strip())
        elif op == 'state':
            if b.get('state') not in STATES: raise ValueError('没有这个状态')
            self.days.set_state(b.get('n'), b['state'])
        elif op == 'update':
            new = {k: b[k] for k in ('text', 'by', 'done_when') if k in b}
            if 'text' in new: new['text'] = need(b)
            if 'by' in new: new['by'] = clock(new['by'])
            self.days.update(b.get('n'), **new)
        elif op == 'rest': self.days.rest(bool(b.get('on')))
        else: raise ValueError('不认识这个操作')

    def do_backlog(self, b):
        op, text = b.get('op'), str(b.get('text') or '')
        if op not in ('tick', 'pick'): raise ValueError('不认识这个操作')
        if not any(t == text for _, _, _, t in self.days.backlog()): raise ValueError('清单里没有这一行了，可能刚被改过')
        if op == 'tick': self.days.tick(text, b.get('done'))
        else: self.days.add(text, src=text)

    def do_say(self, b):
        text = str(b.get('text') or '').strip()
        if not text: raise ValueError('还没写内容')
        return {'id': board.say(self.home, need(b, 'to'), text)}

    def do_ask(self, b):
        """One click on an ask, or on what an agent decided: yes or no, with a sentence when the person wrote one."""
        if b.get('say') not in ('yes', 'no'): raise ValueError('不认识这个操作')
        progress.answer(self.home, str(b.get('id') or ''), b['say'] == 'yes', b.get('text'))

    def do_overlay(self, b): switch.turn(self.home, bool(b.get('on')))

    def do_news(self, b):
        """The person has seen the news. With `text` (what the page showed) only that part goes: more may have come since."""
        if b.get('op') != 'read': raise ValueError('不认识这个操作')
        f = self.home / 'news.md'; cur = text_of(f); seen = b.get('text', cur)
        if not cur.startswith(seen): return
        if cur[len(seen):].strip(): save_text(f, cur[len(seen):])
        else: f.unlink(missing_ok=True)


class Handler(http.server.BaseHTTPRequestHandler):
    def log_message(self, *a): pass

    def reply(self, code, data, kind='application/json'):
        raw = data if isinstance(data, bytes) else json.dumps(data, ensure_ascii=False).encode('utf-8')
        try:
            self.send_response(code)
            for k, v in (('Content-Type', f'{kind}; charset=utf-8'), ('Content-Length', len(raw)), ('Cache-Control', 'no-store'),
                         ('X-Content-Type-Options', 'nosniff'), ('Content-Security-Policy', CSP)): self.send_header(k, str(v))
            self.end_headers(); self.wfile.write(raw)
        except ConnectionError: pass      # the page was closed

    def known_host(self):
        port = self.server.server_address[1]
        return self.headers.get('Host') in (f'127.0.0.1:{port}', f'localhost:{port}')

    def attempt(self, work):
        """Run one request and answer with its result, or with one sentence when it fails."""
        try: self.reply(200, work())
        except json.JSONDecodeError: self.reply(500, {'error': '今天的计划文件读不出来，看看 days 文件夹里今天那份'})
        except (ValueError, KeyError) as e: self.reply(400, {'error': str(e.args[0] if e.args else e)})
        except PermissionError: self.reply(500, {'error': '文件正被别的程序占用，稍后再试'})
        except Exception as e: self.reply(500, {'error': f'{type(e).__name__}：{e}'})

    def do_GET(self):
        if not self.known_host(): return self.reply(403, {'error': '只接受本机地址'})
        path = self.path.partition('?')[0]
        if path in PAGES: self.reply(200, (HERE / 'web' / PAGES[path]).read_bytes(), 'text/html')
        elif path == '/api/ping': self.reply(200, {'dayplan': True, 'home': self.server.panel.tag})
        elif path == '/api/state': self.attempt(self.server.panel.state)
        else: self.reply(404, {'error': '没有这个地址'})

    def do_POST(self):
        size = self.headers.get('Content-Length', '')
        if not (size.isascii() and size.isdigit()): return self.reply(400, {'error': '请求没写长度'})
        if int(size) > BODY_MAX:      # read a moderately long one away so the refusal arrives; drop anything huge
            if int(size) <= 4_000_000: self.rfile.read(int(size))
            return self.reply(400, {'error': '内容太长'})
        raw = self.rfile.read(int(size))      # read first: closing on an unread body can lose the refusal on its way back
        kind = self.headers.get('Content-Type', '').partition(';')[0].strip().lower()
        if not self.known_host() or self.headers.get('X-Dayplan') != '1' or kind != 'application/json':
            return self.reply(403, {'error': '只接受面板自己的请求'})
        p = self.server.panel
        act = {'/api/day': p.do_day, '/api/backlog': p.do_backlog, '/api/say': p.do_say, '/api/ask': p.do_ask, '/api/news': p.do_news,
               '/api/overlay': p.do_overlay}.get(self.path)
        if not act: return self.reply(404, {'error': '没有这个地址'})
        try: body = json.loads(raw)
        except (ValueError, RecursionError): body = None
        if not isinstance(body, dict): return self.reply(400, {'error': '请求不是一个 JSON 对象'})

        def work():
            with p.lock: return {'ok': True, **(act(body) or {})}
        self.attempt(work)


class Server(http.server.ThreadingHTTPServer):
    allow_reuse_address = os.name != 'nt'      # on Windows that option lets two programs share a port
    daemon_threads = True

    def __init__(self, port, home, cfg):
        self.panel = Panel(home, cfg); super().__init__(('127.0.0.1', port), Handler)

    def server_bind(self):
        if os.name == 'nt': self.socket.setsockopt(socket.SOL_SOCKET, socket.SO_EXCLUSIVEADDRUSE, 1)
        super().server_bind()


def tag_of(home):
    """A short mark of whose folder a panel serves, so a panel for another folder on the same port is not mistaken for ours."""
    return hashlib.sha1(str(pathlib.Path(home).resolve()).encode()).hexdigest()[:12]


def running(port, home):
    """Whether the port is this panel, for this folder, already."""
    c = http.client.HTTPConnection('127.0.0.1', port, timeout=3)
    try:
        c.request('GET', '/api/ping')
        ping = json.loads(c.getresponse().read())
        return ping.get('dayplan') is True and ping.get('home') == tag_of(home)
    except (OSError, ValueError, AttributeError, http.client.HTTPException): return False
    finally: c.close()


def show(url):
    """An Edge window without tabs or address bar where there is one, else the browser."""
    if os.name == 'nt':
        spots = [pathlib.Path(os.environ[v]) / 'Microsoft/Edge/Application/msedge.exe'
                 for v in ('ProgramFiles(x86)', 'ProgramFiles', 'LOCALAPPDATA') if os.environ.get(v)]
        edge = next((str(p) for p in spots if p.exists()), None) or shutil.which('msedge')
        if edge: subprocess.Popen([edge, f'--app={url}']); return
    webbrowser.open(url)


def main(argv, home, cfg):
    ap = argparse.ArgumentParser(prog='dayplan.py panel')
    ap.add_argument('--port', type=int, default=cfg.get('panel', {}).get('port', 8765))
    ap.add_argument('--open', action='store_true', help='open the page')
    o = ap.parse_args(argv); url = f'http://127.0.0.1:{o.port}/'
    try: srv = Server(o.port, home, cfg)
    except OSError:
        if not running(o.port, home): sys.exit(f'端口 {o.port} 用不了，可能被别的程序占着：用 --port 换一个，或在 config.json 里写 panel.port')
        print(f'面板已经开着：{url}'); srv = None
    if o.open: show(url)
    if not srv: return
    progress.watch(home, cfg); watch.start(home)
    print(f'面板：{url}（按 Ctrl+C 关掉）', flush=True)
    try: srv.serve_forever()
    except KeyboardInterrupt: pass
    finally: srv.server_close()
