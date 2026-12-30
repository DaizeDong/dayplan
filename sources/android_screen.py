"""When the phone was put down and picked up again, from its screen on and off history over adb. A long gap at
night is a fair guess at sleep for a person who carries the phone all day. Read only. It is a guess, not a
measurement: a band or watch through `health_connect` is better where there is one.

The phone keeps about one day of this history, so the source has to reach the phone at least once a day.

config: adb (path of adb), serial, hours (the shortest gap worth reporting, default 5: shorter ones are mostly time at a desk).
"""
import datetime as dt, pathlib, re, subprocess

TITLE = '手机作息'
NEEDS = 'adb, the phone plugged in with USB debugging allowed, or its Wi-Fi address in `wifi`'
EVENT = re.compile(r'time="?(\d{4}-\d{2}-\d{2} \d{2}:\d{2}:\d{2})"? type=(SCREEN_INTERACTIVE|SCREEN_NON_INTERACTIVE)')


def collect(since, cfg, ctx):
    adb = pathlib.Path(cfg['adb']).expanduser() if cfg.get('adb') else None
    if not adb or not adb.exists(): raise RuntimeError('config.json 里手机作息的 adb 没写，或者那个位置不存在')
    r = subprocess.run([str(adb), '-s', ctx.phone(adb, cfg), 'shell', 'dumpsys usagestats'], capture_output=True, text=True,
                       encoding='utf-8', errors='replace', timeout=90)
    if r.returncode: raise RuntimeError('手机没连上，或者没点允许 USB 调试')
    events = sorted({(dt.datetime.strptime(a, '%Y-%m-%d %H:%M:%S'), b) for a, b in EVENT.findall(r.stdout)})
    least, off, out, last = float(cfg.get('hours', 5)) * 3600, None, [], since
    for t, kind in events:
        if kind == 'SCREEN_NON_INTERACTIVE': off = t
        elif off:
            gap = (t - off).total_seconds()
            if gap >= least and t.timestamp() > since:
                out.append(f'{t:%m-%d} 放下手机 {off:%H:%M}，拿起 {t:%H:%M}，中间 {int(gap // 3600)} 小时 {int(gap % 3600 // 60)} 分')
                last = max(last, t.timestamp())
            off = None
    if not out: return ''
    return '按屏幕亮灭推算的作息（不是手环测的；日期是拿起手机那天）：\n' + '\n'.join(out), last
