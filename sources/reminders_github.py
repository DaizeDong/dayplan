"""A reminders export (one JSON object a line: title, due_at, state) kept in a GitHub repository.

config: account (a user `gh` is logged in to), path (gh api path of the file), skip (regex on titles: left out).
"""
import datetime as dt, json, os, re, subprocess

TITLE = '提醒器，七天内到期'
NEEDS = 'gh logged in to the account, path of the export file'


def collect(since, cfg, ctx):
    tok = subprocess.run(['gh', 'auth', 'token', '-u', cfg['account']], capture_output=True, text=True).stdout.strip()
    if not tok: raise RuntimeError(f"gh 没有登录 {cfg['account']}，先 gh auth login")
    r = subprocess.run(['gh', 'api', cfg['path'], '-H', 'Accept: application/vnd.github.raw'], capture_output=True, text=True,
                       encoding='utf-8', env={**os.environ, 'GH_TOKEN': tok}, timeout=60)
    if r.returncode: raise RuntimeError('提醒器的导出读不到')
    day, out, skip = dt.date.today(), [], cfg.get('skip')
    for x in (json.loads(l) for l in r.stdout.split('\n') if l.strip()):
        due, t = str(x.get('due_at') or '')[:10], re.sub(r'\s+', ' ', str(x.get('title')))
        if x.get('state') != 'pending' or not due or (skip and re.search(skip, t)): continue
        if day - dt.timedelta(days=2) <= dt.date.fromisoformat(due) <= day + dt.timedelta(days=7): out.append(f'{due[5:]} {t[:120]}')
    return '\n'.join(sorted(set(out)))
