"""Any program as a source: a script in another language, a decrypt tool, an export job. The program gets one JSON
object on standard input and prints one JSON object. PLUGINS.md, "Source Contract: Any Program", has every field.

config: argv (the command as a list; `{home}` becomes the person's folder), timeout (seconds, default 120),
plus anything else the program wants: the whole entry is passed to it.
"""
import json, os, subprocess

TITLE = '外部程序'
NEEDS = 'argv：命令，写成列表'
SCHEMA = 1
HIDDEN = 0x08000000 if os.name == 'nt' else 0


def collect(since, cfg, ctx):
    if not cfg.get('argv'): raise RuntimeError('config.json 里这个信息源没写 argv')
    argv = [str(a).replace('{home}', str(ctx.home)) for a in cfg['argv']]
    ask = {'schema': SCHEMA, 'kind': 'source', 'since': since, 'home': str(ctx.home), 'config': cfg}
    try:
        r = subprocess.run(argv, input=json.dumps(ask, ensure_ascii=False), capture_output=True, text=True, encoding='utf-8',
                           errors='replace', timeout=int(cfg.get('timeout', 120)), creationflags=HIDDEN)
    except FileNotFoundError: raise RuntimeError(f'找不到程序 {argv[0]}')
    except subprocess.TimeoutExpired: raise RuntimeError(f'{argv[0]} 超时没有回答')
    try: reply = json.loads(r.stdout[r.stdout.find('{'):r.stdout.rfind('}') + 1])
    except ValueError: raise RuntimeError(f'{argv[0]} 没有按约定回答（退出码 {r.returncode}）：{(r.stderr or r.stdout).strip()[-200:]}')
    if reply.get('schema') != SCHEMA: raise RuntimeError(f'{argv[0]} 的回答不是第 {SCHEMA} 版约定')
    if r.returncode or not reply.get('ok'): raise RuntimeError(str(reply.get('need') or reply.get('error') or f'{argv[0]} 退出码 {r.returncode}')[:200])
    rows = [(x[0], str(x[1]), float(x[2]), bool(x[3]), str(x[4]), str(x[5])) for x in reply.get('rows') or []]
    text = '\n'.join(t for t in (ctx.chat_text(rows) if rows else '', '\n'.join(ctx.mask(l, 400) for l in str(reply.get('text') or '').splitlines() if l.strip())) if t)
    return (text, float(reply['mark'])) if reply.get('mark') is not None else text
