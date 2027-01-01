"""Daily health summary from the Xiaomi wearable app's own database (steps, heart rate, stress, SpO2, calories,
sleep). Reads plaintext tables from an export already made by apps.py; no decryption of anything.

usage: health.py <sealed file> [sealed file for the other region]  ->  writes health_daily.csv next to the sealed file(s)
"""
import collections, csv, datetime as dt, json, pathlib, re, sqlite3, sys, tempfile
sys.path.insert(0, str(pathlib.Path(__file__).parent))
import settings
from unpack import members

TABLES = ['hr_record', 'step_record', 'calorie_record', 'stress_record', 'spo2_record', 'sleep_segment', 'weight_item_record']


WANTED = r'/(cn|us)/fitness_data(-wal)?$'


def _open(blob_main, blob_wal):
    d = pathlib.Path(tempfile.mkdtemp()); (d / 'd').write_bytes(blob_main)
    if blob_wal: (d / 'd-wal').write_bytes(blob_wal)
    c = sqlite3.connect(d / 'd'); c.text_factory = lambda x: x.decode('utf-8', 'replace'); return c


def regions(sealed_path):
    """{'cn'|'us': {table: [(time, value_json)]}} from one app export."""
    want = re.compile(WANTED)
    blobs = {}
    for name, b in members(sealed_path, lambda n, s: want.search(n)):
        m = want.search(name); region, is_wal = m.group(1), bool(m.group(2))
        blobs.setdefault(region, {})['wal' if is_wal else 'main'] = b
    out = {}
    for region, parts in blobs.items():
        if 'main' not in parts or parts['main'][:15] != b'SQLite format 3': continue
        c = _open(parts['main'], parts.get('wal'))
        out[region] = {}
        for t in TABLES:
            try: out[region][t] = c.execute(f'SELECT time, value FROM "{t}"').fetchall()
            except sqlite3.OperationalError: out[region][t] = []
    return out


def day_key(epoch_s):
    return dt.datetime.fromtimestamp(epoch_s).strftime('%Y-%m-%d')


def summarize(all_regions):
    """{date: {metric: value}} merged across regions, de-duplicated by (table, time)."""
    seen, days = set(), collections.defaultdict(lambda: collections.defaultdict(list))
    for region in all_regions.values():
        for table, rows in region.items():
            for t, v in rows:
                key = (table, t)
                if key in seen: continue
                seen.add(key)
                try: j = json.loads(v)
                except (ValueError, TypeError): continue
                d = day_key(t)
                if table == 'hr_record' and 'bpm' in j: days[d]['hr'].append(j['bpm'])
                elif table == 'step_record' and 'steps' in j: days[d]['steps'].append(j['steps'])
                elif table == 'calorie_record' and 'calories' in j: days[d]['kcal'].append(j['calories'])
                elif table == 'stress_record' and 'stress' in j: days[d]['stress'].append(j['stress'])
                elif table == 'spo2_record' and 'spo2' in j: days[d]['spo2'].append(j['spo2'])
                elif table == 'weight_item_record' and 'time' not in j: pass
                elif table == 'sleep_segment' and j.get('bedtime'):
                    mins = sum(j.get(k, 0) for k in ('sleep_deep_duration', 'sleep_light_duration', 'sleep_rem_duration', 'sleep_awake_duration') if isinstance(j.get(k), (int, float)))
                    wake = j.get('device_wake_up_time') or t
                    days[day_key(wake)]['sleep_min'].append(mins or None)
                    if j.get('avg_hr'): days[day_key(wake)].setdefault('sleep_avg_hr', []).append(j['avg_hr'])
    rows = []
    for d in sorted(days):
        m = days[d]
        rows.append({
            'date': d,
            'steps': sum(m.get('steps', [])) or '',
            'kcal': round(sum(m.get('kcal', [])), 1) if m.get('kcal') else '',
            'hr_avg': round(sum(m['hr']) / len(m['hr']), 1) if m.get('hr') else '',
            'hr_min': min(m['hr']) if m.get('hr') else '',
            'hr_max': max(m['hr']) if m.get('hr') else '',
            'stress_avg': round(sum(m['stress']) / len(m['stress']), 1) if m.get('stress') else '',
            'spo2_min': min(m['spo2']) if m.get('spo2') else '',
            'sleep_min': sum(x for x in m.get('sleep_min', []) if x) or '',
        })
    return rows


if __name__ == '__main__':
    sys.stdout.reconfigure(encoding='utf-8')
    merged = {}
    for p in settings.arguments():
        for region, tables in regions(p).items():
            merged.setdefault(region, collections.defaultdict(list))
            for t, rows in tables.items(): merged[region][t] += rows
    rows = summarize(merged)
    out = pathlib.Path(settings.arguments()[0]).parent / 'health_daily.csv'
    with open(out, 'w', newline='', encoding='utf-8') as f:
        w = csv.DictWriter(f, fieldnames=['date', 'steps', 'kcal', 'hr_avg', 'hr_min', 'hr_max', 'stress_avg', 'spo2_min', 'sleep_min'])
        w.writeheader(); w.writerows(rows)
    print(f'{len(rows)} 天，写到 {out}')
    for r in rows[-10:]: print(r)
