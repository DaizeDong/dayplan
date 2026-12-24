"""GitHub notifications of each account `gh` is logged in to.

config: accounts [user names].
"""
import datetime as dt, json, os, subprocess

TITLE = 'GitHub'
NEEDS = 'gh logged in to each account'


def collect(since, cfg, ctx):
    out, failed = [], []
    at = dt.datetime.fromtimestamp(since, dt.timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ')
    for user in cfg['accounts']:
        tok = subprocess.run(['gh', 'auth', 'token', '-u', user], capture_output=True, text=True).stdout.strip()
        r = tok and subprocess.run(['gh', 'api', f'notifications?all=true&since={at}'], capture_output=True, text=True, encoding='utf-8',
                                   env={**os.environ, 'GH_TOKEN': tok}, timeout=40)
        if not r or r.returncode: failed.append(f'{user} 没读到'); continue
        out += [f"{x['repository']['full_name']} {x['reason']} | {x['subject']['title'][:100]}" for x in json.loads(r.stdout)
                if x['reason'] not in ('ci_activity', 'state_change')]
    if len(failed) == len(cfg['accounts']): raise RuntimeError('GitHub 一个账号都没读到，检查 gh auth login')
    text = '\n'.join(failed + out)
    return (text, since) if failed else text      # the mark stays while an account is unread
