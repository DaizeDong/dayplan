"""Example source in Python: tickets from a made-up help desk export.

Copy this file into `<your folder>/sources/`, name it after the place it reads, and list it in config.json:

    {"id": "tickets", "use": "acme_tickets", "title": "Acme tickets", "path": "~/exports/tickets.json", "me": "lin"}

The export is a JSON list of {"id", "title", "assignee", "updated" (unix time), "state"}.
"""
import json, pathlib

TITLE = 'Acme tickets'
NEEDS = 'path: the exported tickets.json; me: your user name there'


def collect(since, cfg, ctx):
    f = pathlib.Path(cfg['path']).expanduser()
    if not f.exists(): raise RuntimeError(f'Export the tickets to {f} first')      # one sentence the person can act on
    mine = [t for t in json.loads(f.read_text(encoding='utf-8')) if t['assignee'] == cfg['me'] and t['updated'] > since]
    if not mine: return ''                                                       # nothing new
    lines = [f"#{t['id']} {t['state']}: {ctx.mask(t['title'])}" for t in mine]
    return '\n'.join(lines), max(t['updated'] for t in mine)                       # text, and how far it got
