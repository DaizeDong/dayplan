"""One plan per day: a short list of things with a time each, kept as <data_dir>/days/<date>.json.

    {"day": "2030-01-02", "rest": false,
     "items": [{"n": 1, "text": "title: detail", "by": "22:00", "done_when": "what done looks like",
                "state": "open", "at": "2030-01-02T18:00:00", "src": "the backlog line it was picked from"}]}

state is open, doing, done or dropped. `by` is HH:MM or null. `src` is optional: when an item came from a line of
backlog.md, ticking either one ticks the other.

A day starts at `day_start` o'clock (config.json, default 4), so a late night belongs to the day before, and a
`by` earlier than that hour means the small hours of the next calendar date.

Everything that shows or changes the day plan goes through this module: the command line (`dayplan.py day ...`),
the chat hook, the desktop overlay and the panel. They can run at the same time, so every write replaces the
whole file and reads never cache.
"""
import contextlib, datetime as dt, hashlib, json, os, pathlib, re, tempfile, time

ITEM = re.compile(r'^(\s*)- \[([ x])\] (.+?)\s*$')
STATES = ('open', 'doing', 'done', 'dropped')
WEEK = '一二三四五六日'


def save_text(path, text):
    """Replace a file whole. A sync client may hold it for a moment, so try a few times."""
    path = pathlib.Path(path); path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(f'{path.name}.{os.getpid()}.tmp')
    tmp.write_text(text, encoding='utf-8', newline='\n')
    for k in range(6):
        try: os.replace(tmp, path); return
        except PermissionError:
            if k == 5: tmp.unlink(missing_ok=True); raise
            time.sleep(0.15)


def read_text(path):
    """Read a file whole, waiting out the moment a sync client or another writer holds it."""
    for k in range(6):
        try: return pathlib.Path(path).read_text(encoding='utf-8')
        except PermissionError:
            if k == 5: raise
            time.sleep(0.15)


@contextlib.contextmanager
def locked(root):
    """One writer at a time per folder of lists, across processes: the hook's commands, the overlay and the panel
    all read, change and replace the same files. The lock is a file in the temp folder, never in the synced one."""
    name = pathlib.Path(tempfile.gettempdir()) / ('dayplan-' + hashlib.sha1(str(pathlib.Path(root).resolve()).encode()).hexdigest()[:16] + '.lock')
    end = time.time() + 5
    while True:
        try: fd = os.open(name, os.O_CREAT | os.O_EXCL | os.O_WRONLY); break
        except FileExistsError:
            with contextlib.suppress(OSError):
                if time.time() - name.stat().st_mtime > 15: name.unlink()      # left behind by a process that died
            if time.time() > end: raise TimeoutError('清单正被别的程序改，稍后再试')
            time.sleep(0.03)
        except PermissionError: time.sleep(0.03)      # Windows: the previous holder is deleting it right now
    try: yield
    finally:
        os.close(fd)
        with contextlib.suppress(OSError): name.unlink()


def clock(by):
    """'22:00' from what a person typed: a full-width colon or a missing zero is fine. None for nothing."""
    if not by: return None
    m = re.fullmatch(r'\s*(\d{1,2})\s*[:：]\s*(\d{2})\s*', str(by))
    if not m or int(m[1]) > 23 or int(m[2]) > 59: raise ValueError(f'时间要写成 22:00 这样：{by}')
    return f'{int(m[1]):02d}:{m[2]}'


class Days:
    """The day plans and the backlog of one person. `root` is the folder of the lists (data_dir)."""

    def __init__(self, root, day_start=4, one_at_a_time=False):
        self.root, self.start, self.one = pathlib.Path(root), int(day_start), bool(one_at_a_time)
        self.backlog_file = self.root / 'backlog.md'

    @classmethod
    def of(cls, cfg): return cls(cfg['data_dir'], cfg.get('day_start', 4), cfg.get('one_at_a_time', False))

    # time
    def now(self): return dt.datetime.now().replace(microsecond=0)
    def day_of(self, t): return (t - dt.timedelta(hours=self.start)).date()
    def today(self): return self.day_of(self.now())
    def file(self, d): return self.root / 'days' / f'{d.isoformat()}.json'

    def due(self, d, by):
        """The moment an item of day d is due, or None. An hour before day_start is on the next calendar date."""
        if not by: return None
        h, m = map(int, by.split(':'))
        return dt.datetime.combine(d + dt.timedelta(days=h < self.start), dt.time(h, m))

    # the plan of one day
    def load(self, d=None):
        """The plan of day d (default today), or None when no plan was made."""
        try: return json.loads(read_text(self.file(d or self.today())))
        except FileNotFoundError: return None

    def save(self, plan):
        save_text(self.file(dt.date.fromisoformat(plan['day'])), json.dumps(plan, ensure_ascii=False, indent=1))

    def plan(self, d=None):
        d = d or self.today()
        return self.load(d) or {'day': str(d), 'items': []}

    @staticmethod
    def open_items(plan): return [i for i in (plan or {}).get('items', []) if i['state'] in ('open', 'doing')]

    def ordered(self, plan):
        """Items as they should be shown: not done first, by due time, then by number. Dropped ones are left out."""
        d, far = dt.date.fromisoformat(plan['day']), dt.datetime.max
        its = [i for i in plan.get('items', []) if i['state'] != 'dropped']
        return sorted(its, key=lambda i: (i['state'] == 'done', self.due(d, i.get('by')) or far, i['n']))

    def shown(self, plan):
        """The items to put in front of the person. With `one_at_a_time` only one that is not done: what they are doing,
        or else the next one due. One whose time has passed waits behind it, so it never hides the next deadline."""
        its = self.ordered(plan)
        live = [i for i in its if i['state'] != 'done']
        if not self.one or len(live) < 2: return its
        d, now, far = dt.date.fromisoformat(plan['day']), self.now(), dt.datetime.max
        due = lambda i: self.due(d, i.get('by'))
        first = min(live, key=lambda i: (i['state'] != 'doing', 2 if not due(i) else due(i) <= now, due(i) or far, i['n']))
        return [first] + [i for i in its if i['state'] == 'done']

    @staticmethod
    def line(i):
        s = f"{i['n']}. {i['text']}"
        if i.get('by'): s += f"（{i['by']} 前）"
        if i.get('done_when'): s += f"，做到「{i['done_when']}」算完成"
        return s

    def add(self, text, by=None, done_when=None, src=None, d=None):
        """Add one item to day d. The same backlog line is not added twice. Returns the item, or None when it was there."""
        if not isinstance(text, str) or not text.strip(): raise ValueError('要加的事不能是空的')
        by = clock(by)
        with locked(self.root):
            p = self.plan(d)
            if src and any(i.get('src') == src and i['state'] != 'dropped' for i in p['items']): return None
            item = {'n': max([i['n'] for i in p['items']], default=0) + 1, 'text': text.strip(), 'by': by, 'done_when': done_when or None,
                    'state': 'open', 'at': self.now().isoformat(), **({'src': src} if src else {})}
            p['items'].append(item); self.save(p)
        return item

    def set_state(self, n, state, d=None):
        """Set item n of day d to a state. With a `src`, the backlog line is ticked or unticked to match. The backlog
        is written first: if it is held by another program nothing changes, instead of the two files disagreeing."""
        if state not in STATES: raise ValueError(state)
        with locked(self.root):
            p = self.plan(d)
            hit = next((i for i in p['items'] if i['n'] == n), None)
            if not hit: raise KeyError(f'今天没有第 {n} 件')
            if hit.get('src') and state != 'dropped': self._tick_backlog(hit['src'], state == 'done')
            hit.update(state=state, at=self.now().isoformat()); self.save(p)
        return hit

    def update(self, n, d=None, **fields):
        """Change text, by, done_when or look of item n."""
        with locked(self.root):
            p = self.plan(d)
            hit = next((i for i in p['items'] if i['n'] == n), None)
            if not hit: raise KeyError(f'今天没有第 {n} 件')
            if 'text' in fields:
                if not isinstance(fields['text'], str) or not fields['text'].strip(): raise ValueError('要做的事不能是空的')
                hit['text'] = fields['text'].strip()
            if 'by' in fields: hit['by'] = clock(fields['by'])
            if 'done_when' in fields: hit['done_when'] = fields['done_when'] or None
            if 'look' in fields: hit['look'] = fields['look']      # what it still waits for, core/ready.py
            self.save(p)
        return hit

    def rest(self, flag=True, d=None):
        with locked(self.root):
            p = self.plan(d); p['rest'] = bool(flag); self.save(p)
        return p

    def relink(self, pairs):
        """A backlog line was reworded: items of the days around today that were picked from it follow, so that
        ticking one still ticks the other. pairs: [(old text, new text)]."""
        pairs = dict(pairs)
        if not pairs: return
        with locked(self.root):
            for k in (-1, 0, 1):
                p = self.load(self.today() + dt.timedelta(days=k))
                hits = [i for i in (p or {}).get('items', []) if i.get('src') in pairs]
                for i in hits: i['src'] = pairs[i['src']]
                if hits: self.save(p)

    # the backlog: one item per `- [ ] text` line, grouped under `## ` headings
    def backlog(self):
        """[(section, is a sub item, ticked, text)] in file order."""
        out, sec = [], ''
        if not self.backlog_file.exists(): return out
        for ln in read_text(self.backlog_file).split('\n'):      # not splitlines: that also cuts at U+2028 inside a line
            m = ITEM.match(ln)
            if ln.startswith('## '): sec = ln[3:].strip()
            elif m: out.append((sec, bool(m[1]), m[2] == 'x', m[3]))
        return out

    def _tick_backlog(self, text, done):
        if not self.backlog_file.exists(): return False
        lines = read_text(self.backlog_file).split('\n')
        same = [(k, ITEM.match(ln)) for k, ln in enumerate(lines) if ITEM.match(ln) and ITEM.match(ln)[3] == text]
        if not same: return False
        k, m = next(((k, m) for k, m in same if (m[2] == 'x') != done), same[0])      # of two equal lines, the one that still differs
        lines[k] = f"{m[1]}- [{'x' if done else ' '}] {text}"
        save_text(self.backlog_file, '\n'.join(lines))
        return True

    def tick_backlog(self, text, done):
        """Tick or untick the backlog line with exactly this text. Returns whether it was found."""
        with locked(self.root): return self._tick_backlog(text, done)

    def tick(self, text, done=None):
        """Tick a backlog line (toggle when done is None) and every item of today that was picked from it."""
        with locked(self.root):
            cur = [d for _, _, d, t in self.backlog() if t == text]
            if not cur: return False
            done = (not all(cur)) if done is None else bool(done)
            self._tick_backlog(text, done)      # first: a held backlog must leave the day file alone too
            p = self.plan()
            hits = [i for i in p['items'] if i.get('src') == text and i['state'] != 'dropped']
            for i in hits: i.update(state='done' if done else 'open', at=self.now().isoformat())
            if hits: self.save(p)
        return True


def cli(o, home, cfg):
    """`dayplan.py day <verb>`: what a chat session runs to record what the person said."""
    from . import ready
    days = Days.of(cfg); d = days.today()
    if o.verb in ('later', 'off', 'on'):      # how the chat hook behaves; kept in the person's folder, not with the lists
        f = pathlib.Path(home) / 'state.json'
        try: state = json.loads(read_text(f))
        except (FileNotFoundError, ValueError): state = {}
        if o.verb == 'later': state['later'] = (days.now() + dt.timedelta(minutes=int(o.arg or 60))).isoformat()
        else: state['off'] = o.verb == 'off'
        save_text(f, json.dumps(state, ensure_ascii=False, indent=1)); print('ok'); return
    if o.verb == 'ahead':
        from . import threads
        last = None
        for day, at, _, title, text in threads.ahead(days.root, int(o.arg or 7)):
            if day != last: print(f"{day:%m-%d} 周{WEEK[day.weekday()]}" + ('（过了）' if day < days.now().date() else '（今天）' if day == days.now().date() else '')); last = day
            print(f"  {at + ' ' if at else ''}{title}" + ('（截止）' if threads.DATED.match(text)[2] == '前' else ''))
        return
    if o.verb == 'show':
        for k in reversed(range(int(o.arg or 1))):
            x = d - dt.timedelta(days=k); p = days.load(x)
            print(f"{x} 周{WEEK[x.weekday()]}: " + ('没定计划' if p is None else '休息' if p.get('rest') and not days.open_items(p) else ''))
            for i in days.ordered(p or {'day': str(x)}):
                print(f"  [{i['state']}] {days.line(i)}")
                if i['state'] == 'open' and (i.get('look') or {}).get('text') == i['text']: print(''.join(f'        {x}\n' for x in ready.lines(i['look'])), end='')
        return
    try:
        if o.verb == 'add': days.add(o.arg, o.by, o.done_when)
        elif o.verb in ('rest', 'unrest'): days.rest(o.verb == 'rest')
        else:
            if o.arg is None or not str(o.arg).isdigit(): raise ValueError(f'{o.verb} 后面要跟第几件，例如 day {o.verb} 2')
            days.set_state(int(o.arg), {'start': 'doing', 'done': 'done', 'drop': 'dropped', 'open': 'open'}[o.verb])
    except (ValueError, KeyError, TimeoutError) as e: raise SystemExit(str(e.args[0]))
    for i in days.ordered(days.plan()): print(f"[{i['state']}] {days.line(i)}")
    if o.verb == 'add': ready.start(home, cfg)
