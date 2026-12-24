"""The whole loop on the made-up profile, with a real model: read the notes, judge, change the lists.
Run: python -X utf8 tests/run_demo.py [codex|claude|llmcall]      (works on a copy; profiles/demo stays as it is)"""
import datetime as dt, json, pathlib, re, shutil, subprocess, sys, tempfile
ROOT = pathlib.Path(__file__).resolve().parent.parent
home = pathlib.Path(tempfile.mkdtemp(prefix='dayplan-demo-')) / 'demo'; shutil.copytree(ROOT / 'profiles' / 'demo', home)
for f in home.rglob('*.md'):      # {D}, {D+8}: dates in the demo are counted from today, so it never goes stale
    f.write_text(re.sub(r'\{D([+-]\d+)?\}', lambda m: f'{dt.date.today() + dt.timedelta(days=int(m.group(1) or 0)):%m-%d}', f.read_text(encoding='utf-8')), encoding='utf-8')
if len(sys.argv) > 1:
    cfg = json.loads((home / 'config.json').read_text(encoding='utf-8')); cfg['runner'] = {'use': sys.argv[1]}
    (home / 'config.json').write_text(json.dumps(cfg, ensure_ascii=False), encoding='utf-8')
r = subprocess.run([sys.executable, '-X', 'utf8', str(ROOT / 'dayplan.py'), '--home', str(home), 'sync'], capture_output=True, text=True, encoding='utf-8')
print(r.stdout[-3000:], r.stderr[-1500:], sep='\n')
print('=== backlog.md'); print((home / 'data' / 'backlog.md').read_text(encoding='utf-8'))
print('=== news'); print((home / 'news.md').read_text(encoding='utf-8') if (home / 'news.md').exists() else '（无）')
shutil.rmtree(home.parent, ignore_errors=True)
