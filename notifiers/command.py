"""Any program as a notifier: a chat bot, a mail sender, a relay of your own. It gets one JSON object on standard
input ({"schema": 1, "kind": "notify", "text": ..., "home": ..., "config": ...}) and exits 0 when the person was told.

config: argv (the command as a list; `{home}` becomes the person's folder), timeout (seconds, default 60).
"""
import json, os, subprocess

TITLE = '外部程序'
NEEDS = 'argv：命令，写成列表'
HIDDEN = 0x08000000 if os.name == 'nt' else 0


def send(text, cfg, ctx):
    if not cfg.get('argv'): raise RuntimeError('config.json 里这个通知方式没写 argv')
    argv = [str(a).replace('{home}', str(ctx.home)) for a in cfg['argv']]
    ask = {'schema': 1, 'kind': 'notify', 'text': text, 'home': str(ctx.home), 'config': cfg}
    r = subprocess.run(argv, input=json.dumps(ask, ensure_ascii=False), capture_output=True, text=True, encoding='utf-8',
                       errors='replace', timeout=int(cfg.get('timeout', 60)), creationflags=HIDDEN)
    if r.returncode: raise RuntimeError(f'{argv[0]} 退出码 {r.returncode}：{(r.stderr or r.stdout).strip()[-200:]}')
