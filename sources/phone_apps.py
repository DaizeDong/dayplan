"""Apps on an Android phone of Xiaomi whose data lives only inside the phone, read with the phone's own backup service over the
cable or Wi-Fi. Nothing is signed in to. In the quiet hours this starts phone/nightly.py in the background, which reads one app at
a time once nobody has touched the phone for half an hour. This file only reports what is new. Setup: docs/PHONE.md.

config: adb, serial (usb id), wifi (host:port), helper (usb id of a second phone), data (folder), key (secret ref), quiet_hours,
        plan ({package: least hours between reads}), look ([packages read once]), readers (a file of one's own readers),
        chats ([names shown as conversations]), keep_out ([names never in the digest]).
"""
import csv, datetime as dt, json, pathlib, subprocess, sys, time

TITLE = '手机应用'
NEEDS = '小米手机插着线、或者打开了无线调试；设置见 docs/PHONE.md'
EVERY = 1800            # each app has its own clock in nightly.py
TOOLS = pathlib.Path(__file__).resolve().parent.parent / 'phone'


def start_reading(ctx):
    """A second start ends at once by itself."""
    args = [sys.executable, '-X', 'utf8', str(TOOLS / 'nightly.py'), '--home', str(ctx.home)]
    log = open(ctx.home / 'phone_apps.log', 'a', encoding='utf-8')
    if sys.platform != 'win32': return subprocess.Popen(args, stdin=subprocess.DEVNULL, stdout=log, stderr=log, start_new_session=True)
    for flags in (0x08000000 | 0x01000000, 0x08000000):         # no window; outlive the task that started it where allowed
        try: return subprocess.Popen(args, stdin=subprocess.DEVNULL, stdout=log, stderr=log, creationflags=flags)
        except OSError: continue


def overdue(cfg):
    """Apps of the plan that have not been read for days, as one line."""
    if not cfg['state'].exists(): return ''
    state = json.loads(cfg['state'].read_text('utf-8')); first = min(state['tried'].values(), default=time.time())
    late = [p for p, hours in cfg['plan'].items() if time.time() - state['read'].get(p, first) > (hours + 52) * 3600]
    return '手机应用好几天没读到：' + '、'.join(f"{p}（{state['said'].get(p, '没轮到')}）" for p in late) if late else ''


def health(path, floor):
    if not path.exists(): return []
    with open(path, encoding='utf-8') as f: days = list(csv.DictReader(f))[-3:]
    cutoff, out = (dt.datetime.fromtimestamp(floor) - dt.timedelta(days=1)).strftime('%Y-%m-%d'), []
    for d in days:
        bits = [d['steps'] and f"步数 {d['steps']}", d['hr_avg'] and f"最低/平均心率 {d['hr_min']}/{d['hr_avg']}", d['stress_avg'] and f"压力均值 {d['stress_avg']}",
                d['sleep_min'] and f"睡眠 {d['sleep_min']} 分钟", d['spo2_min'] and f"血氧最低 {d['spo2_min']}"]
        if d['date'] >= cutoff: out.append(f"{d['date']} 手环：" + '，'.join(x for x in bits if x))
    return out


def collect(since, cfg, ctx):
    if str(TOOLS) not in sys.path: sys.path.insert(0, str(TOOLS))
    import settings
    cfg = settings.load(str(ctx.home))
    import library, reach
    reach.device(cfg)            # keeps the wireless way open; when the phone is out, what was read before is still reported
    a, b = cfg.get('quiet_hours') or (2, 14)
    if a <= dt.datetime.now().hour < b: start_reading(ctx)
    now = time.time(); floor, out, talk = max(since, now - 2 * 86400), cfg.get('keep_out', []), cfg.get('chats', [])
    marks = lambda names: ','.join('?' * len(names))
    # New is what was read since, not what was written since: an app is read hours after its messages came. Two weeks back at most, chats first.
    c = library.table()
    rows = c.execute(f'SELECT app, chat, at, who, text FROM items WHERE seen > ? AND at > ? AND app NOT IN ({marks(out)}) ORDER BY app IN ({marks(talk)}) DESC, at DESC LIMIT 200',
                     (since, now - 14 * 86400, *out, *talk)).fetchall(); c.close()
    chats = [('dm', f'{app}·{chat}', at, who == '我', who, text) for app, chat, at, who, text in reversed(rows) if app in talk]
    lines = [f'{dt.datetime.fromtimestamp(at):%m-%d %H:%M} {app}：{ctx.mask(text)}' for app, chat, at, who, text in rows if app not in talk]
    return '\n'.join(filter(None, [overdue(cfg), *health(cfg['health_csv'], floor), ctx.chat_text(chats) if chats else '', *lines])), now
