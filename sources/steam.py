"""Which Steam games were played, from the file Steam keeps on this computer. No sign-in, no network, read only.

A game is reported again each time its last session is newer than the last run. Steam writes the file every few minutes and when it closes.

config: path (Steam's folder; found by itself on Windows).
"""
import datetime as dt, pathlib, re

TITLE = 'Steam'
NEEDS = 'Steam signed in on this computer'


def tree(text):
    """Valve's nested "key" "value" format as dicts with lower case keys."""
    stack, key = [{}], None
    for m in re.finditer(r'"((?:[^"\\]|\\.)*)"|([{}])', text):
        if m[2] == '{': stack[-1][(key or '').lower()] = d = {}; stack.append(d); key = None
        elif m[2]: stack.pop()
        elif key is None: key = m[1]
        else: stack[-1][key.lower()] = m[1]; key = None
    return stack[0]


def folder(cfg):
    if cfg.get('path'): return pathlib.Path(cfg['path']).expanduser()
    try:
        import winreg
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, r'Software\Valve\Steam') as k: return pathlib.Path(winreg.QueryValueEx(k, 'SteamPath')[0])
    except (ImportError, OSError): return None


def collect(since, cfg, ctx):
    home = folder(cfg); files = list(home.glob('userdata/*/config/localconfig.vdf')) if home else []
    if not files: raise RuntimeError('没找到 Steam 的记录：config.json 里的 path 不对，或者这台电脑没登录过 Steam')
    names, shelves = {}, home / 'steamapps' / 'libraryfolders.vdf'
    for shelf in tree(shelves.read_text(encoding='utf-8', errors='replace')).get('libraryfolders', {}).values() if shelves.exists() else ():
        for f in pathlib.Path(shelf['path'].replace('\\\\', '\\')).glob('steamapps/appmanifest_*.acf'):
            app = tree(f.read_text(encoding='utf-8', errors='replace')).get('appstate', {}); names[app.get('appid')] = app.get('name')
    rows = []
    for f in files:
        d = tree(f.read_text(encoding='utf-8', errors='replace')).get('userlocalconfigstore', {})
        for number, app in d.get('software', {}).get('valve', {}).get('steam', {}).get('apps', {}).items():
            at = int(app.get('lastplayed', 0)) if isinstance(app, dict) else 0
            if at > since: rows.append((at, names.get(number) or f'编号 {number}', int(app.get('playtime', 0)) / 60, int(app.get('playtime2wks', 0)) / 60))
    if not rows: return ''
    rows.sort()
    return 'Steam 游戏记录：\n' + '\n'.join(f'{dt.datetime.fromtimestamp(a):%m-%d %H:%M} 最后一次玩「{n}」，近两周 {w:.1f} 小时，一共 {t:.0f} 小时' for a, n, t, w in rows), rows[-1][0]
