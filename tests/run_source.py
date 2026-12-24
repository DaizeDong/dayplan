"""Try one source by hand:  python -X utf8 tests/run_source.py <id> --days 2 --home <your folder>
Prints what it finds since then. Never writes marks."""
import argparse, json, pathlib, sys, time

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent))
from core import plugins


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('id'); ap.add_argument('--days', type=float, default=2); ap.add_argument('--home', help='your folder; else DAYPLAN_HOME')
    o = ap.parse_args()
    import dayplan
    home = dayplan.find_home(o.home)
    config = json.loads((home / 'config.json').read_text(encoding='utf-8'))
    entry = next((s for s in config['sources'] if s['id'] == o.id), None)
    if not entry: sys.exit(f"config.json 里没有 {o.id}，有：{', '.join(s['id'] for s in config['sources'])}")
    source = plugins.load(entry['use'], home)
    # A source that limits how often it is read cannot be tried here: this runner keeps no record of the read.
    if getattr(source, 'EVERY', 0): sys.exit(f'{o.id} 限制读取频率，这个测试脚本不记时间，所以不跑它')
    try: r = source.collect(time.time() - o.days * 86400, entry, plugins.Ctx(home, config))
    except RuntimeError as e: sys.exit(f'没读到：{e}')
    print(r[0] if isinstance(r, tuple) else r)


if __name__ == '__main__':
    sys.stdout.reconfigure(encoding='utf-8')
    main()
