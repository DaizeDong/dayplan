"""Sleep from a band or watch, through Android's Health Connect.

The band's own app writes sleep into Health Connect on the phone. Health Connect can export everything on a schedule
as one zip into a cloud folder (Settings > Health Connect > Manage data > Backup and restore > Scheduled export, daily).
Point that at a folder which also syncs to this computer and nothing has to be plugged in.

config: path (the zip, a folder that holds it, or a list of either), days (nights to show on the first read, default 7).
"""
import datetime as dt, pathlib, shutil, sqlite3, zipfile

TITLE = '手环睡眠'
NEEDS = 'path：Health Connect 定期导出的压缩包，或放它的文件夹（要同步到这台电脑）'
EVERY = 3 * 3600
STAGE = {1: '醒', 4: '浅睡', 5: '深睡', 6: '快速眼动'}


def newest(cfg, home):
    paths = cfg['path'] if isinstance(cfg['path'], list) else [cfg['path']]
    found = []
    for p in paths:
        p = pathlib.Path(p).expanduser()
        if not p.is_absolute(): p = home / p
        if p.is_file(): found.append(p)
        elif p.is_dir(): found += [f for f in p.glob('*.zip') if 'health' in f.name.lower()]
    return max(found, key=lambda f: f.stat().st_mtime) if found else None


def seconds(v):
    """Health Connect stores epoch milliseconds; accept seconds, micro- and nanoseconds as well."""
    v = float(v)
    while v > 1e11: v /= 1000
    return v


def nights(db):
    """[(start, end, {stage: minutes})] from whatever sleep-session table this export has."""
    names = [r[0] for r in db.execute("select name from sqlite_master where type='table'")]
    table = next((n for n in names if 'sleep' in n.lower() and 'session' in n.lower()), None)
    if not table: return None
    cols = [r[1] for r in db.execute(f'pragma table_info("{table}")')]
    pick = lambda *want: next((c for c in cols if c.lower() in want), None)
    start, end, key = pick('start_time'), pick('end_time'), pick('row_id', 'id')
    if not start or not end: return None
    stages, st = {}, next((n for n in names if 'sleep' in n.lower() and 'stage' in n.lower()), None)
    if st and key:
        sc = [r[1].lower() for r in db.execute(f'pragma table_info("{st}")')]
        if {'parent_key', 'stage_start_time', 'stage_end_time', 'stage_type'} <= set(sc):
            for parent, a, b, kind in db.execute(f'select parent_key, stage_start_time, stage_end_time, stage_type from "{st}"'):
                d = stages.setdefault(parent, {}); d[kind] = d.get(kind, 0) + (seconds(b) - seconds(a)) / 60
    rows = db.execute(f'select {key or "null"}, "{start}", "{end}" from "{table}" order by "{start}"').fetchall()
    return [(seconds(a), seconds(b), stages.get(k, {})) for k, a, b in rows if a and b and seconds(b) > seconds(a)]


def collect(since, cfg, ctx):
    f = newest(cfg, ctx.home)
    if not f or f.stat().st_mtime <= since: return ''
    if f.stat().st_size == 0: raise RuntimeError('Health Connect 导出的压缩包是空的。在手机的 Health Connect 里点一次「立即导出」，还是空就换一个导出位置')
    tmp = ctx.tmp('hc')
    try:
        with zipfile.ZipFile(f) as z:
            member = next((n for n in z.namelist() if z.open(n).read(16).startswith(b'SQLite format 3')), None)
            if not member: raise RuntimeError('Health Connect 的压缩包里没有数据库文件')
            (tmp / 'hc.db').write_bytes(z.read(member))
        db = sqlite3.connect(f'file:{(tmp / "hc.db").as_posix()}?mode=ro', uri=True)
        try: found = nights(db)
        finally: db.close()
    finally: shutil.rmtree(tmp, ignore_errors=True)
    if found is None: raise RuntimeError('Health Connect 的导出里没有睡眠表。在手环的 App 里打开同步到 Health Connect，并勾上睡眠')
    floor = max(since - 86400, f.stat().st_mtime - cfg.get('days', 7) * 86400)
    out, at = [], lambda t: dt.datetime.fromtimestamp(t)
    for a, b, stage in found:
        if b <= floor: continue
        mins = round((b - a) / 60); line = f'{at(b):%m-%d} 睡 {at(a):%H:%M} 到 {at(b):%H:%M}，{mins // 60} 小时 {mins % 60} 分'
        parts = [f'{STAGE[k]} {round(v)} 分' for k, v in sorted(stage.items()) if k in STAGE and v >= 1]
        out.append(line + ('（' + '、'.join(parts) + '）' if parts else ''))
    if not out: return ''
    return f'# {cfg.get("title", TITLE)}（Health Connect {at(f.stat().st_mtime):%m-%d %H:%M} 导出；日期是醒来那天）\n' + '\n'.join(out), f.stat().st_mtime
