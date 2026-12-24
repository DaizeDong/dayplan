"""Microsoft To Do, from a copy of the desktop app's database: tasks added or changed since, and tasks ticked off.

config: db_root (the app's AccountsRoot folder), skip_lists (SQL LIKE patterns of list names to leave out).
"""
import datetime as dt, pathlib, shutil, sqlite3

TITLE = 'Microsoft To Do'
NEEDS = 'the Microsoft To Do app, signed in'


def day(stamp):
    """A UTC time of the database as a local date; the year only when it is not this one, so old things look old."""
    if not stamp: return '?'
    d = dt.datetime.fromisoformat(str(stamp)[:19]).replace(tzinfo=dt.timezone.utc).astimezone()
    return f"{d:{'%m-%d' if d.year == dt.date.today().year else '%Y-%m-%d'}}"


def collect(since, cfg, ctx):
    root = pathlib.Path(cfg['db_root']).expanduser() if cfg.get('db_root') else None
    if not root or not any(root.glob('*/todosqlite.db')): raise RuntimeError('找不到 Microsoft To Do 的数据库，装好并登录，或检查 config.json 的 db_root')
    tmp, added, done = ctx.tmp('todo'), [], []
    skip = cfg.get('skip_lists', [])
    lists = 'FROM tasks t JOIN task_folders f ON f.local_id = t.task_folder_local_id WHERE t.deleted = 0' + ' AND f.name NOT LIKE ?' * len(skip)
    try:
        for src in root.glob('*/todosqlite.db*'):
            (tmp / src.parent.name).mkdir(exist_ok=True); shutil.copyfile(src, tmp / src.parent.name / src.name)
        for db in tmp.glob('*/todosqlite.db'):
            con = sqlite3.connect(db)
            for l, t, due, made, changed in con.execute(
                    f"SELECT f.name, t.subject, t.due_date, t.created_datetime, t.last_modified_date_time {lists} AND t.status <> 'Completed' "
                    "AND max(coalesce(t.last_modified_date_time, ''), t.created_datetime) >= ?",
                    (*skip, dt.datetime.fromtimestamp(since, dt.timezone.utc).strftime('%Y-%m-%dT%H:%M:%S'))):
                due = f'到期 {str(due)[:10]}，' if due else ''
                added.append(f'{l} | {t}（{due}建 {day(made)}，改 {day(changed or made)}）')
            # completed_datetime holds a date without a time, so the whole first day counts.
            done += [f'{l} | {t}（勾掉 {str(d)[5:10]}）' for l, t, d in con.execute(
                f"SELECT f.name, t.subject, t.completed_datetime {lists} AND t.status = 'Completed' AND t.completed_datetime >= ?",
                (*skip, dt.date.fromtimestamp(since).isoformat()))]
            con.close()
    finally: shutil.rmtree(tmp, ignore_errors=True)
    return '\n'.join(added + (['勾掉的：'] + done if done else []))
