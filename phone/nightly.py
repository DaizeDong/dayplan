"""Read the phone's apps into the library while the person sleeps. Started in the background by the day plan's phone_apps source.
usage: nightly.py --home <folder> [--now]
Each app has its own clock, so a run that is cut short goes on where it stopped. An app is only read after nobody has touched the phone
for half an hour and while it plays nothing, checked again before every app, because reading stops the app for some seconds. Ends at the last hour."""
import datetime as dt, json, os, pathlib, re, subprocess, sys, threading, time
sys.path.insert(0, str(pathlib.Path(__file__).parent))
import apps, health, library, settings
from reach import adb, device
from unpack import members

QUIET = 1800


def resting(cfg, dev):
    """Nobody has touched the phone for a while and it plays nothing. The screen alone says little: it may be set to stay on while charging."""
    power = adb(cfg, '-s', dev, 'shell', 'dumpsys power'); touched = re.search(r'lastUserActivityTime=\d+ \((\d+) ms ago\)', power)
    if not touched or int(touched[1]) < QUIET * 1000: return False
    media = adb(cfg, '-s', dev, 'shell', 'dumpsys media_session')
    return bool(media) and not re.search(r'state=(PLAYING|3\b|PlaybackState \{state=(PLAYING|3\b))', media)


def load(path): return json.loads(path.read_text('utf-8')) if path.exists() else {'read': {}, 'tried': {}, 'said': {}}


def save(path, state): new = path.with_suffix('.tmp'); new.write_text(json.dumps(state, ensure_ascii=False, indent=1), 'utf-8'); os.replace(new, path)


def due(cfg, state, now):
    """What to read now. `plan` gives the least hours between two reads of an app; `look` lists apps read once, to see what they hold. The longest untried first, so one app that hangs cannot hold up the others."""
    plan = [p for p, hours in cfg['plan'].items() if now - state['read'].get(p, 0) >= hours * 3600]
    return sorted(plan, key=lambda p: state['tried'].get(p, 0)) + sorted((p for p in cfg.get('look', []) if p not in state['read']), key=lambda p: state['tried'].get(p, 0))


def one(cfg, dev, package, folder):
    """Read one app and put it into the library. Returns a short result for the state file."""
    wants = re.compile(health.WANTED) if package == 'com.xiaomi.wearable' else library.READERS.get(package, (0, None))[1]
    row = apps.export(dev, folder, package, wants.pattern if wants else '')
    if not row['whole']: raise RuntimeError(row.get('said') or 'not whole')
    sealed = folder / f'{package}.sealed'
    if package == 'com.xiaomi.wearable':
        subprocess.run([sys.executable, '-X', 'utf8', health.__file__, '--home', cfg['home'], str(sealed)], check=True, timeout=180, stdin=subprocess.DEVNULL, capture_output=True); os.replace(folder / 'health_daily.csv', cfg['health_csv']); return 'health table'
    if not wants: return f"kept for a look, {row['kept'][0]} files"
    n, fresh = library.add(package, {k: b for k, b in members(sealed, lambda k, s: wants.search(k))})
    if not n: raise RuntimeError('read, but no rows: the app may have changed its format')
    return f'{n} rows, {fresh} new'


def alone(path):
    """True for the only run. The lock goes with the process, so a crash leaves nothing behind."""
    alone.f = open(path, 'a+'); alone.f.seek(0)
    try:
        if os.name == 'nt': import msvcrt; msvcrt.locking(alone.f.fileno(), msvcrt.LK_NBLCK, 1)
        else: import fcntl; fcntl.flock(alone.f, fcntl.LOCK_EX | fcntl.LOCK_NB)
        return True
    except OSError: return False


def main(cfg, now=False):
    path = pathlib.Path(cfg['state']); folder = pathlib.Path(cfg['export_dir']); folder.mkdir(parents=True, exist_ok=True); a, b = cfg.get('quiet_hours') or (2, 14)
    if not alone(str(path) + '.lock'): return print('another run is on')
    tried = set()
    while now or a <= dt.datetime.now().hour < b:
        state = load(path); left = [p for p in due(cfg, state, time.time()) if p not in tried]
        if not left: break
        dev = device(cfg)
        if dev and resting(cfg, dev):
            p = left[0]; tried.add(p)
            state['tried'][p] = time.time(); state['said'][p] = 'started, never finished'; save(path, state)
            watch = threading.Timer(900, os._exit, (1,)); watch.daemon = True; watch.start()      # a hung read ends the run; the next one starts with another app
            try: said = one(cfg, dev, p, folder); state['read'][p] = time.time()
            except Exception as e: said = f'failed: {type(e).__name__}: {str(e)[-200:]}'
            watch.cancel(); state['said'][p] = f'{dt.datetime.now():%m-%d %H:%M} {said}'; save(path, state); print(p, said, flush=True)
        elif now: print('the phone is away or in use'); break
        else: time.sleep(120)


if __name__ == '__main__': sys.stdout.reconfigure(encoding='utf-8'); main(settings.load(), now='--now' in sys.argv)
