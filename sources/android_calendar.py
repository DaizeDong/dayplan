"""The calendar kept on an Android phone, read over adb: what is coming up in the next days, with repeating events
expanded. Read only. For a person whose real schedule is in the phone's own calendar and not in a cloud one.

config: adb (path of adb), serial, days (how far ahead, default 7), skip (optional regular expression: titles the
person does not want carried into the lists).

Upcoming events are a state, not a stream: the text is returned when the list changed or a new day began, else ''.
"""
import datetime as dt, hashlib, pathlib, re, subprocess

TITLE = '手机日历'
NEEDS = 'adb, the phone plugged in with USB debugging allowed, or its Wi-Fi address in `wifi`'
WEEK = '一二三四五六日'


def collect(since, cfg, ctx):
    adb = pathlib.Path(cfg['adb']).expanduser() if cfg.get('adb') else None
    if not adb or not adb.exists(): raise RuntimeError('config.json 里手机日历的 adb 没写，或者那个位置不存在')
    now = dt.datetime.now(); start = int(now.timestamp() * 1000); end = start + int(cfg.get('days', 7)) * 86400000
    cmd = f'content query --uri content://com.android.calendar/instances/when/{start}/{end} --projection title:begin:allDay --sort "begin ASC"'
    r = subprocess.run([str(adb), '-s', ctx.phone(adb, cfg), 'shell', cmd], capture_output=True, text=True, encoding='utf-8', errors='replace', timeout=60)
    if r.returncode or 'Exception' in (r.stdout + r.stderr)[:400]:
        raise RuntimeError('手机没连上，或者没点允许 USB 调试' if 'device' in (r.stderr + r.stdout).lower() else (r.stderr or r.stdout).strip()[:160])
    skip, lines = re.compile(cfg['skip']) if cfg.get('skip') else None, []
    for part in re.split(r'(?m)^Row: \d+ ', r.stdout)[1:]:
        m = re.match(r'title=(.*), begin=(\d+), allDay=(\d)\s*\Z', part.rstrip('\r\n'), re.S)
        if not m or (skip and skip.search(m[1])): continue
        t = dt.datetime.fromtimestamp(int(m[2]) / 1000)
        lines.append(f"{t:%m-%d} 周{WEEK[t.weekday()]} " + ('全天' if m[3] == '1' else f'{t:%H:%M}') + f' {ctx.mask(m[1], 80)}')
    seen = ctx.home / f"android_calendar-{cfg['serial']}.seen"      # what was handed on last time, and on which day
    mark = hashlib.sha1(('\n'.join(lines) + f'{now:%Y-%m-%d}').encode()).hexdigest()
    if seen.exists() and seen.read_text(encoding='utf-8').strip() == mark: return ''
    seen.write_text(mark, encoding='utf-8')
    return f'今后 {cfg.get("days", 7)} 天手机日历里的安排（固定安排每次都会列，已经在清单或当天计划里的不用重复加）：\n' + ('\n'.join(lines) or '没有')
