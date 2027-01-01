"""Open reminders that fall due soon, read from the schedule-reminder database on this computer.

config: db (path of the database), skip (regex on titles: left out), skip_sources (who wrote them: left out).
"""
import datetime as dt, pathlib, re, sqlite3

TITLE = 'Reminders, due within seven days'
NEEDS = 'path of the schedule-reminder database'


def day_of(due):
    """The local date. A time is stored in UTC, so an evening would otherwise read as the next day."""
    t = dt.datetime.fromisoformat(due.replace('Z', '+00:00'))
    return (t.astimezone() if t.tzinfo else t).date()


def collect(since, cfg, ctx):
    db = pathlib.Path(cfg['db']).expanduser()
    if not db.is_file(): raise RuntimeError('提醒库不在')
    con = sqlite3.connect(f'{db.as_uri()}?mode=ro', uri=True, timeout=10)
    try: rows = con.execute("select title, due_at, source from items where state = 'pending' and due_at is not null").fetchall()
    finally: con.close()
    day, out, skip = dt.date.today(), [], cfg.get('skip')
    for title, due, source in rows:
        t = re.sub(r'\s+', ' ', str(title))
        if source in cfg.get('skip_sources', []) or (skip and re.search(skip, t)): continue
        d = day_of(due)
        if day - dt.timedelta(days=2) <= d <= day + dt.timedelta(days=7): out.append(f'{d:%m-%d} {t[:120]}')
    return '\n'.join(sorted(set(out)))
