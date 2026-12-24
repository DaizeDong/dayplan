"""Example of a source that is a separate program. It speaks the JSON contract of PLUGINS.md and could be written
in any language. This one reads a made-up chat export (one JSON object per line) and returns chat rows.

config.json:

    {"id": "acme-chat", "use": "command", "title": "Acme chat",
     "argv": ["python", "examples/programs/acme_chat.py"], "export": "examples/programs/chat.jsonl", "me": "lin"}
"""
import json, pathlib, sys

ask = json.load(sys.stdin)
cfg, since = ask['config'], ask['since']
export = pathlib.Path(cfg['export']).expanduser()
if not export.exists():      # the person has to do something: say what, exit 1
    print(json.dumps({'schema': 1, 'ok': False, 'need': f'Export the chat to {export} first'})); sys.exit(1)
rows, last = [], since
for line in export.read_text(encoding='utf-8').splitlines():
    m = json.loads(line)
    if m['time'] <= since: continue
    kind = 'group' if m.get('group') else 'dm'
    rows.append([kind, m.get('group') or m['with'], m['time'], m['from'] == cfg['me'], m['from'], m['text']])
    last = max(last, m['time'])
print(json.dumps({'schema': 1, 'ok': True, 'rows': rows, 'mark': last}, ensure_ascii=False))
