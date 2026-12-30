"""Look into app exports: which databases, which tables, how many rows, newest date. No contents.   usage: peek.py <file>..."""
import json, pathlib, re, sqlite3, sys, tempfile, time
sys.path.insert(0, str(pathlib.Path(__file__).parent)); sys.stdout.reconfigure(encoding='utf-8')
import settings
from unpack import members
NOISE = re.compile(r'(?i)(datatransport|measurement|exoplayer|crash|bugly|umeng|sensors|apm|firebase|workdb|android_metadata|room_master|sqlite_|abtest|/ut\.db|mipush|npth|matrix|perf|webview.*/(Web Data|QuotaManager|Trust|Reporting|Network Persist)|Shared Dictionary|adsdk|appsflyer|braze|amplitude|leanplum|growthbook|logs?\.db|image_?cache|google_app)')


def look(src):
    t0, out = time.time(), []
    with tempfile.TemporaryDirectory() as tmp:
        dbs, short, odd = [], {}, []
        for n, d in members(src, lambda n, s: s < 900 << 20):
            if n == '_left_out.jsonl': continue
            base = re.sub(r'-(wal|shm|journal)$', '', n)
            if d[:15] == b'SQLite format 3' or base != n:
                if NOISE.search(n): continue
                p = pathlib.Path(tmp) / (str(short.setdefault(base, len(short))) + n[len(base):]); p.write_bytes(d)
                if base == n: dbs.append((n, p))
            elif len(d) > 8192 and re.search(r'(?i)(\.db|\.sqlite\d?|\.realm|/db/[^/.]+)$', n): odd.append(f'{n.split("/", 2)[-1]}({len(d) >> 10}K {d[:4].hex()})')
        for n, p in dbs:
            try:
                c = sqlite3.connect(p); T = [t for t, in c.execute("SELECT name FROM sqlite_master WHERE type='table'") if not NOISE.search(t)]
                R = sorted(((c.execute(f'SELECT count(*) FROM "{t}"').fetchone()[0], t) for t in T), reverse=True); c.close()
                R = [f'{t}={k}' for k, t in R if k > 1][:9]
                if R: out.append((p.stat().st_size, f'  {n.split("/", 2)[-1][-70:]} {p.stat().st_size >> 10}K: ' + ' '.join(R)))
            except Exception as e: out.append((0, f'  读不了 {n[-60:]} {str(e)[:50]}'))
    print(f'## {pathlib.Path(src).stem} ({time.time() - t0:.0f}s)', *[x for _, x in sorted(out, reverse=True)[:7]], *(['  不是明文: ' + ' '.join(odd)[:300]] if odd else []), sep='\n', flush=True)


for f in settings.arguments():
    try: look(f)
    except Exception as e: print('##', f[-40:], type(e).__name__, e, flush=True)
