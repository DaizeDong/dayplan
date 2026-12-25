"""The strip on the desktop: always on top, transparent, one line with the thing to do now and the time left.

    python -X utf8 dayplan.py --home <your folder> overlay            keep it open
    python -X utf8 dayplan.py --home <your folder> overlay --check    draw it once and exit (smoke test)

Click the text to expand or collapse, drag to move, right click for the menu. A box ticks its item. It shows the
same day file as the command line, the chat hook and the panel, so a change made anywhere appears within seconds.
Written for Windows. Elsewhere it opens on a solid background and is not tested.
"""
import ctypes, datetime as dt, hashlib, os, pathlib, subprocess, sys
import tkinter as tk
import tkinter.font as tkfont

from core.day import Days
from panel import progress

REPO = pathlib.Path(__file__).resolve().parents[1]
WIN = os.name == 'nt'
FAMILY = 'Microsoft YaHei UI'
WARN_MIN = 30             # the first reminder comes this long before an item is due
POLL_MS = 2000
WRAP = 720                # pixels; a longer title goes on to the next line
KEY = '#010101'           # painted in this colour means see-through
BG, BOX = '#111827', '#1f2937'
C_DONE, C_NOW, C_NEXT, C_TEXT, C_DIM, C_LATE = '#6b7280', '#4ade80', '#fbbf24', '#f3f4f6', '#9ca3af', '#f87171'


def title(text): return text.partition('：')[0].strip()


def span(td):
    h, m = divmod(max(0, int(td.total_seconds() // 60)), 60)
    return f'{h}时{m:02d}分' if h else f'{m}分'


def stamp(p):
    try: return p.stat().st_mtime_ns
    except OSError: return 0


def monitor(x, y):
    """(left, top, right, bottom) of the screen nearest to a point, or None where it cannot be asked."""
    if not WIN: return None
    from ctypes import wintypes as w

    class Info(ctypes.Structure): _fields_ = [('size', w.DWORD), ('all', w.RECT), ('work', w.RECT), ('flags', w.DWORD)]
    u = ctypes.WinDLL('user32')
    u.MonitorFromPoint.argtypes, u.MonitorFromPoint.restype = [w.POINT, w.DWORD], w.HANDLE
    u.GetMonitorInfoW.argtypes = [w.HANDLE, ctypes.POINTER(Info)]
    i = Info(ctypes.sizeof(Info))
    ok = u.GetMonitorInfoW(u.MonitorFromPoint(w.POINT(x, y), 2), ctypes.byref(i))
    return (i.all.left, i.all.top, i.all.right, i.all.bottom) if ok else None


def only_one(home):
    """Claim the one overlay of this folder. Returns something to hold on to, or None when one is already open."""
    if WIN:
        k = ctypes.WinDLL('kernel32', use_last_error=True)
        name = 'dayplan-overlay-' + hashlib.sha1(str(home.resolve()).lower().encode()).hexdigest()[:12]
        ctypes.set_last_error(0)
        handle = k.CreateMutexW(None, False, name)
        return None if ctypes.get_last_error() == 183 else handle      # 183: it exists already
    import fcntl
    f = open(home / 'overlay.lock', 'w')
    try: fcntl.flock(f, fcntl.LOCK_EX | fcntl.LOCK_NB); return f
    except OSError: return None


class App:
    def __init__(self, home, cfg):
        self.home, self.days = home, Days.of(cfg)
        self.pos_file, self.news_file = home / 'overlay-pos.txt', home / 'news.md'
        self.task_file, self.work = home / 'board' / 'tasks.json', ''
        self.root = r = tk.Tk()
        r.overrideredirect(True); r.configure(bg=KEY); r.attributes('-topmost', True)
        if WIN: r.attributes('-transparentcolor', KEY)
        self.f_big, self.f = (tkfont.Font(family=FAMILY, size=n, weight='bold') for n in (14, 12))
        self.f_s = tkfont.Font(family=FAMILY, size=10)
        self.f_x = tkfont.Font(family=FAMILY, size=12, weight='bold', overstrike=True)
        self.expanded = self.moved = self.pressed = self.news = False
        self.seen, self.fired = None, set()
        self.plan, self.rows, self.day = None, [], self.days.today()
        self.unread = self.failed = ''      # the plan cannot be read; something the person clicked did not work
        self.menu = tk.Menu(r, tearoff=0)
        self.menu.add_command(label='打开面板', command=self.open_panel)
        self.menu.add_command(label='退出', command=r.destroy)
        self.body = tk.Frame(r, bg=KEY); self.body.pack()
        try: self.x, self.y = map(int, self.pos_file.read_text().split(','))
        except (OSError, ValueError): self.x, self.y = r.winfo_screenwidth() - 460, 60
        r.geometry(f'+{self.x}+{self.y}')      # before the window first shows, or it stays in the top left corner
        self.refresh()

    def run(self):
        self.loop(); self.keep_top(); self.root.mainloop()

    # data
    def read(self):
        """Everything drawing needs. Whatever is wrong with the file ends here, as one line on the screen."""
        self.day = self.days.today()
        try:
            self.plan = p = self.days.load(self.day)
            self.rows = [(i['n'], title(i['text']), i.get('by'), self.days.due(self.day, i.get('by')), i['state'] == 'done')
                         for i in (self.days.ordered(p) if p else [])]
            self.unread = ''
        except Exception as e: self.plan, self.rows, self.unread = None, [], f'今天的计划读不出来（{type(e).__name__}）'
        try: self.news = bool(self.news_file.read_text(encoding='utf-8').strip())
        except (OSError, ValueError): self.news = False
        try:
            states = [t.get('state') for t in progress.load(self.task_file).values()]
            self.work = '，'.join(f'{states.count(s)} 个{w}' for s, w in (('doing', '在做'), ('blocked', '卡住'), ('owner', '等你')) if s in states)
        except (OSError, ValueError, AttributeError): self.work = ''

    def refresh(self):
        """Redraw when a file or the minute changed. A plan that could not be read is tried again every time."""
        if self.pressed: return      # a redraw in the middle of a drag would take the text from under the pointer
        now = (stamp(self.days.file(self.days.today())), stamp(self.news_file), stamp(self.task_file), self.days.now().strftime('%d%H%M'))
        if now == self.seen and not self.unread: return
        before = self.unread; self.read()
        if now != self.seen or self.unread != before: self.draw()
        self.seen = now

    def loop(self):
        try: self.refresh(); self.remind()
        finally: self.root.after(POLL_MS, self.loop)

    def keep_top(self):
        self.root.attributes('-topmost', True)
        self.root.after(3000, self.keep_top)

    # what the person does
    def drag(self, w, click):
        w.bind('<ButtonPress-1>', self.on_press); w.bind('<B1-Motion>', self.on_move)
        w.bind('<ButtonRelease-1>', lambda e: self.on_release(click))
        w.bind('<Button-3>', lambda e: self.menu.tk_popup(e.x_root, e.y_root))

    def on_press(self, e):
        self.dx, self.dy = e.x_root - self.root.winfo_x(), e.y_root - self.root.winfo_y()
        self.from_x, self.from_y = e.x_root, e.y_root
        self.pressed, self.moved = True, False

    def on_move(self, e):
        if not self.pressed: return
        if abs(e.x_root - self.from_x) + abs(e.y_root - self.from_y) > 4: self.moved = True      # a shaky click is still a click
        if self.moved:
            self.x, self.y = e.x_root - self.dx, e.y_root - self.dy
            self.root.geometry(f'+{self.x}+{self.y}')

    def on_release(self, click):
        if not self.pressed: return
        self.pressed = False
        if not self.moved: click(); return
        try: self.pos_file.write_text(f'{self.x},{self.y}')
        except OSError: self.fail('位置没记住')

    def flip(self):
        self.expanded = not self.expanded; self.draw()

    def fail(self, text):
        self.failed = text; self.draw()

    def tick(self, n, done):
        """Tick or untick. When it was not written, the strip says so and does not pretend."""
        try: self.days.set_state(n, 'open' if done else 'done', self.day); self.failed = ''
        except Exception as e: self.failed = f'没保存好，看一眼再点（{type(e).__name__}）'
        self.seen = None; self.refresh()

    def open_panel(self):
        """The panel command starts the server when none runs, and opens the page."""
        exe = pathlib.Path(sys.executable)
        if exe.name.lower() == 'pythonw.exe': exe = exe.with_name('python.exe')
        cmd = [str(exe), '-X', 'utf8', str(REPO / 'dayplan.py'), '--home', str(self.home), 'panel', '--open']
        log, p = self.home / 'panel.log', None
        try:
            with open(log, 'wb') as f:
                # hidden console, own group; first try to leave the caller's job, so the panel outlives the overlay
                for more in ({'creationflags': 0x09000200}, {'creationflags': 0x08000200}) if WIN else ({'start_new_session': True},):
                    try: p = subprocess.Popen(cmd, stdin=subprocess.DEVNULL, stdout=f, stderr=f, **more); break
                    except OSError: continue
        except OSError: pass
        if p is None: self.fail('面板没打开'); return
        self.failed = ''; self.draw()
        self.root.after(4000, self.check_panel, p, log)

    def check_panel(self, p, log):
        if not p.poll(): return      # still serving, or it found a running panel and left
        try: why = log.read_text(encoding='utf-8', errors='replace').strip().splitlines()[-1:]
        except OSError: why = []
        self.fail('面板没打开' + ''.join(f'：{w[:80]}' for w in why))

    # drawing
    def draw(self):
        for w in self.body.winfo_children(): w.destroy()
        t, left = self.days.now(), [r for r in self.rows if not r[4]]
        for s in filter(None, (self.unread, self.failed)): self.text(s, C_LATE, self.f)
        for k, (n, name, by, due, done) in enumerate(self.rows if self.expanded else left[:1]):
            tail = '' if done or not due else f'  {by} 前（还剩 {span(due - t)}）' if due > t else f'  过了 {by}'
            color = C_DONE if done else C_LATE if due and due <= t else C_NOW if k == 0 else C_TEXT
            row = tk.Frame(self.body, bg=KEY); row.pack(anchor='w', pady=2)
            box = tk.Label(row, text='✓' if done else ' ', width=2, bg=BOX, fg=C_NOW, font=self.f, cursor='hand2',
                           highlightthickness=2, highlightbackground=C_DONE if done else C_DIM)
            box.bind('<ButtonRelease-1>', lambda e, n=n, done=done: self.tick(n, done))
            box.pack(side='left', anchor='n', padx=(0, 8))
            self.text(name + tail, color, self.f_x if done else self.f_big if k == 0 else self.f, row)
        if not left and not self.unread:
            rest = (self.plan or {}).get('rest')
            self.text('今天的都做完了' if self.rows else '今天休息' if rest else '今天还没定计划', C_DONE, self.f_big)
        if self.news: self.text('有新消息', C_DIM, self.f_s, click=self.open_panel)
        if self.expanded and self.work: self.text('进度：' + self.work, C_DIM, self.f_s, click=self.open_panel)
        if self.expanded:
            bar = tk.Frame(self.body, bg=KEY); bar.pack(anchor='w', pady=(6, 0))
            for label, color, fn in (('面板', C_NEXT, self.open_panel), ('收起', C_DIM, self.flip)):
                b = tk.Label(bar, text=label, bg=BOX, fg=color, font=self.f_s, padx=10, pady=4, cursor='hand2')
                b.pack(side='left', padx=(0, 6))
                b.bind('<ButtonRelease-1>', lambda e, fn=fn: fn())
        self.place()

    def text(self, s, color, font, parent=None, click=None):
        w = tk.Label(parent or self.body, text=s, bg=KEY, fg=color, font=font, anchor='w', justify='left', wraplength=WRAP)
        w.pack(side='left' if parent else 'top', anchor='w')
        self.drag(w, click or self.flip)

    def place(self):
        """Back to where the person dragged it, moved in as far as needed to fit on that screen."""
        r = self.root; r.update_idletasks()
        a, b, c, d = monitor(self.x, self.y) or (0, 0, r.winfo_screenwidth(), r.winfo_screenheight())
        r.geometry(f'+{max(a, min(self.x, c - r.winfo_reqwidth() - 8))}+{max(b, min(self.y, d - r.winfo_reqheight() - 8))}')

    # reminders
    def remind(self):
        t = self.days.now()
        for n, name, by, due, done in self.rows:
            if done or not due: continue
            for when, head, color in ((due - dt.timedelta(minutes=WARN_MIN), f'还有 {WARN_MIN} 分钟', C_NEXT), (due, '到点了', C_LATE)):
                k = (self.day, n, by, head)
                if k not in self.fired and when <= t < when + dt.timedelta(minutes=1):
                    self.fired.add(k); self.toast(head, name, color)

    def toast(self, head, name, color):
        w = tk.Toplevel(self.root)
        w.overrideredirect(True); w.attributes('-topmost', True, '-alpha', 0.94)
        w.configure(bg=BG, highlightbackground=color, highlightthickness=3)
        tk.Label(w, text=head, bg=BG, fg=color, font=self.f_big).pack(padx=28, pady=(14, 2))
        tk.Label(w, text=name, bg=BG, fg=C_TEXT, font=self.f, wraplength=WRAP).pack(padx=28, pady=(0, 14))
        w.update_idletasks()
        w.geometry(f'+{(self.root.winfo_screenwidth() - w.winfo_reqwidth()) // 2}+40')
        for x in (w, *w.winfo_children()): x.bind('<ButtonRelease-1>', lambda e: w.destroy())
        w.after(10000, w.destroy)
        if WIN:
            import winsound
            winsound.MessageBeep(winsound.MB_ICONEXCLAMATION)
        else: w.bell()


def main(argv, home, cfg):
    if '--check' in argv:
        app = App(home, cfg); app.root.update(); app.root.destroy(); print('ok'); return
    one = only_one(home)      # held until the program ends
    if one is None: print('悬浮窗已经开着了'); return
    App(home, cfg).run()
