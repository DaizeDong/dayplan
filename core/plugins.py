"""Sources are plug-ins. One file in sources/ reads one place where a person's plans show up (a mailbox, a chat
program, a task list) and returns what is new there as plain text. Nothing in this folder knows about any one
person: accounts, paths and passwords come from that person's config.json.

A source file has:

    TITLE = 'Gmail'                      # heading over its text
    NEEDS = 'address, app password'      # what the person must set up or log in to; shown by `dayplan doctor`
    EVERY = 0                            # optional: least seconds between two reads (a service that minds being read often)

    def collect(since, cfg, ctx):        # since: unix time of the last successful read
        return text                      # '' when nothing is new; or (text, mark) when the source knows how far it got

The caller saves the mark: the one returned, or else the time the run started. ('', mark) is fine: nothing new, but
read up to mark. For a source with EVERY the caller writes down the try before calling, so a refusal waits as long
as a success does.

`cfg` is this source's entry in config.json, `ctx` is a Ctx (below). When the person has to do something first (log in
again, plug in the phone), raise RuntimeError with one sentence saying what: the mark stays, so nothing is skipped.
Text from chats goes through ctx.chat_text(rows), rows being (kind, chat, unix time, mine, who, text) with kind
'dm', 'group' or 'room'. Everything else builds its own lines. Passwords, codes and links are masked by ctx.mask.
"""
import subprocess, collections, datetime as dt, importlib.util, os, pathlib, re, shutil, sys, tempfile, time

ROOT = pathlib.Path(__file__).resolve().parent.parent
TEXT_CAP = 200
URL = re.compile(r'https?://([^/\s]+)\S*')
SECRET = re.compile(r'(?<![\w@.])(?=[^\s/]*\d)(?=[^\s/]*[A-Za-z])[A-Za-z0-9_\-!@#$%^&*+=.]{12,}(?![\w])|(?<!\d)(?:\d[ -]?){13,19}(?!\d)|(?<![\d.])\d{6}(?![\d.])')

NAMED = re.compile(r'((?:密码|口令|蜜|password|passwd|pwd)\s*[:：=]\s*)\S+', re.I)      # whatever its shape, when it is called one

PARCEL = re.compile(r'(?<![A-Za-z\d])((?:SF|YT|JT|JD|ZTO|STO|DPK)[A-Z]{0,2}\d{9,15}|1Z[A-Z\d]{16})(?![A-Za-z\d])')      # looks like a secret, but tells which parcel is on its way


def mask(t, cap=TEXT_CAP):
    t = URL.sub(r'[链接 \1]', NAMED.sub(r'\1[略]', re.sub(r'\s+', ' ', t or '')))
    return ''.join(part if k % 2 else SECRET.sub('[略]', part) for k, part in enumerate(PARCEL.split(t)))[:cap]


def chat_text(rows, dm_cap=260, room_cap=60, cap=TEXT_CAP):
    """Rows of chats as text: one heading per chat, lines merged while the same person keeps writing."""
    chats = collections.OrderedDict()
    for r in rows: chats.setdefault((r[0], r[1]), []).append(r)
    out = []
    for (kind, name), ms in chats.items():
        keep = room_cap if kind == 'room' else dm_cap
        cut = len(ms) - keep
        out.append(f"\n## {'' if kind == 'dm' else '群 '}{name}" + (f'（只列最近 {keep} 条，前面还有 {cut} 条）' if cut > 0 else ''))
        who = when = None
        for _, _, ts, me, w, t in ms[-keep:]:
            t0, w = dt.datetime.fromtimestamp(ts), '我' if me else ('对方' if kind == 'dm' else str(w)[:12])
            if w != who or when is None or t0 - when > dt.timedelta(minutes=30): out.append(f'{t0:%m-%d %H:%M} {w}：{mask(t, cap)}')
            else: out[-1] += ' / ' + mask(t, cap)
            who, when = w, t0
    return '\n'.join(out).strip()


class Ctx:
    """What a source may use."""
    mask, chat_text = staticmethod(mask), staticmethod(chat_text)

    def __init__(self, home, config):
        self.home, self.config = pathlib.Path(home), config      # home: this person's local folder (marks, keys)

    @staticmethod
    def phone(adb, cfg):
        """The adb name an Android phone answers to now: its serial on the cable, else its `wifi` address (host:port)."""
        ask = lambda *a: subprocess.run([str(adb), *a], capture_output=True, text=True, stdin=subprocess.DEVNULL, timeout=20).stdout.strip()
        if not cfg.get('wifi') or ask('-s', cfg['serial'], 'get-state') == 'device': return cfg['serial']
        ask('connect', cfg['wifi'])
        return cfg['wifi'] if ask('-s', cfg['wifi'], 'get-state') == 'device' else cfg['serial']

    def secret(self, ref):
        """A password or token. 'env:NAME', 'file:path', 'cv://record/field' (credvault), or the value itself."""
        ref = str(ref)
        if ref.startswith('env:'): return os.environ[ref[4:]]
        if ref.startswith('file:'): return pathlib.Path(ref[5:]).expanduser().read_text(encoding='utf-8').strip()
        if ref.startswith('cv://'):
            lib = self.config.get('credvault')
            if not lib: raise RuntimeError('config.json 里没写 credvault 的位置')
            if lib not in sys.path: sys.path.insert(0, lib)
            import credvault
            return credvault.get(ref).reveal()
        return ref

    def tmp(self, prefix):
        """A fresh temporary folder. The caller deletes it; what a killed run left behind over half an hour ago goes first."""
        for old in pathlib.Path(tempfile.gettempdir()).glob(f'dayplan-{prefix}-*'):
            if time.time() - old.stat().st_mtime > 1800: shutil.rmtree(old, ignore_errors=True)
        return pathlib.Path(tempfile.mkdtemp(prefix=f'dayplan-{prefix}-'))


def folders(home, kind):
    """Where plug-ins of one kind live: the person's own folder first, then the shared one."""
    return ([pathlib.Path(home) / kind] if home else []) + [ROOT / kind]


def load(name, home=None, kind='sources'):
    """The plug-in module `name` of one kind: 'sources', 'runners' or 'notifiers'."""
    for folder in folders(home, kind):
        f = folder / f'{name}.py'
        if f.exists():
            spec = importlib.util.spec_from_file_location(f'dayplan_{kind}_{name}', f)
            mod = importlib.util.module_from_spec(spec); spec.loader.exec_module(mod)
            return mod
    raise RuntimeError(f"没有叫 {name} 的{ {'sources': '信息源', 'runners': '模型接法', 'notifiers': '通知方式'}.get(kind, kind) }")


def available(home=None, kind='sources'):
    names = set()
    for folder in folders(home, kind):
        if folder.exists(): names |= {f.stem for f in folder.glob('*.py') if not f.name.startswith('_')}
    return sorted(names)
