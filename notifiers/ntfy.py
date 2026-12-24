"""A push to the phone through an ntfy topic (ntfy.sh, or a server of your own). Anyone who knows the topic can
read it, so pick a long random topic and send only what dayplan sends: a line or two about your list.

config: url (the full topic address), token (optional, an access token reference such as env:NTFY_TOKEN), title (optional).
"""
import urllib.request

TITLE = 'ntfy'
NEEDS = 'url：ntfy 话题的完整地址'


def send(text, cfg, ctx):
    if not cfg.get('url'): raise RuntimeError('config.json 里 ntfy 没写 url')
    req = urllib.request.Request(cfg['url'], data=text.encode('utf-8'), method='POST')
    req.add_header('Title', str(cfg.get('title', 'dayplan')).encode('ascii', 'replace').decode())
    if cfg.get('token'): req.add_header('Authorization', 'Bearer ' + ctx.secret(cfg['token']))
    with urllib.request.urlopen(req, timeout=int(cfg.get('timeout', 20))) as r:
        if r.status >= 300: raise RuntimeError(f'ntfy 回了 {r.status}')
