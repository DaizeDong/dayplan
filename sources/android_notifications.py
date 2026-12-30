"""Notifications that are on an Android phone right now, read only over USB: a net under every app without a reader of
its own. What was swiped away before the read is not there any more.

config: adb (path of adb), serial (USB serial number), skip (packages, regular expression), skip_title (regular
expression), names ({package: name to show}).
"""
import collections, datetime as dt, pathlib, re, subprocess, time

TITLE = '手机通知'
NEEDS = 'adb, the phone plugged in with USB debugging allowed, or its Wi-Fi address in `wifi`'
NOISE = r'android|com\.android\.(systemui|vending|settings|mtp)|com\.termux.*'


def value(record, name):
    m = re.search(rf'\n\s+android\.{name}=\w+ \((.*?)\)(?=\n\s+(?:[\w.]+=|\}}))', record, re.S)
    return re.sub(r'\s+', ' ', m[1]).strip() if m else ''


def collect(since, cfg, ctx):
    adb = pathlib.Path(cfg['adb']).expanduser() if cfg.get('adb') else None
    if not adb or not adb.exists(): raise RuntimeError('config.json 里手机的 adb 没写，或者那个位置不存在')
    phone = ctx.phone(adb, cfg)
    run = lambda *a: subprocess.run([str(adb), '-s', phone, *a], capture_output=True, text=True, encoding='utf-8', errors='replace', timeout=40).stdout
    if run('get-state').strip() != 'device': raise RuntimeError('手机没连上，或者没点允许 USB 调试')
    now, seen = time.time(), collections.OrderedDict()
    skip, dull = re.compile(rf"(?:{NOISE}|{cfg.get('skip') or '(?!)'})\Z"), re.compile(cfg.get('skip_title') or '(?!)')
    for r in re.split(r'\n\s*NotificationRecord\(', run('shell', 'dumpsys notification --noredact').replace('\r', ''))[1:]:
        app, at = re.search(r'pkg=([\w.]+)', r), re.search(r'mUpdateTimeMs=(\d+)', r)
        if not app or not at or int(at[1]) / 1000 <= since or skip.match(app[1]) or 'ONGOING_EVENT' in r[:4000]: continue
        title, text = value(r, 'title'), value(r, 'bigText') or value(r, 'text')
        if not text or dull.search(title): continue
        seen.setdefault((app[1], title, text), int(at[1]) / 1000)
    out = collections.defaultdict(list)
    for (app, title, text), t in sorted(seen.items(), key=lambda x: x[1]):
        out[app].append(f"{dt.datetime.fromtimestamp(t):%m-%d %H:%M} {ctx.mask(title, 60)}：{ctx.mask(text)}")
    return '\n'.join(f"\n## {(cfg.get('names') or {}).get(a, a)}\n" + '\n'.join(v[-8:]) for a, v in out.items()).strip(), now
