"""Play one scenario against one version of dayplan, with the clock set to the scenario's own time.

    python -X utf8 exam/play.py <folder of the version> <file of scenarios> <number> <sample> <purpose>

Prints one JSON object: what was said at once after each batch, what was kept for the daily look, what an agent was
handed, the lists at the end, the log and the model's answers. It runs alone in its own process because the clock is changed for the whole process.
Only the public steps are used (to_inbox, judge, the files of the person's folder), so any version can be played.
"""
import datetime, json, pathlib, shutil, sys, tempfile

HERE = pathlib.Path(__file__).resolve().parent
YEAR = 2030
RULES = (HERE.parent / 'profiles' / 'example' / 'rules.md').read_text(encoding='utf-8')
SECTIONS = ('一、紧急又重要', '二、重要，不紧急', '三、紧急，不太重要', '四、可以放着', '五、在等别人（不用你动，有变化会自动改）')
TITLES = {'agent': '# 代理替你办的事', 'agenda': '# 开会要点', 'hold': '# 待核实', 'someday': '# 以后再说', 'ruled-out': '# 不归你，或已经失效'}
WINDOWS = '他在 Claude 窗口里说的话'      # the source that versions without sources/claude_sessions.py cannot read
RUNNER = '''import sys
sys.path.append({here!r})
from ask import ask as counted
TITLE, NEEDS = 'exam', ''
def ask(prompt, cfg):
    cfg['answers'].append(counted(prompt, cfg['model'], purpose=cfg['purpose'], sample=cfg['sample']))
    return cfg['answers'][-1]
'''


def lists_as_files(lists):
    """The lists of a scenario ({'一': [...], ..., '等': [...], 'hold': [...]}) as the Markdown files dayplan keeps."""
    rows = lambda items: ''.join(f'- [ ] {text}\n' for text in items or [])
    backlog = '# 要你本人做的事\n' + ''.join(f'\n## {title}\n' + rows(lists.get(key)) for key, title in zip('一二三四等', SECTIONS))
    files = {'backlog': backlog, **{name: f'{title}\n\n' + rows(lists.get(name)) for name, title in TITLES.items() if name != 'ruled-out'}}
    return {**files, 'ruled-out': TITLES['ruled-out'] + '\n\n' + ''.join(f'- {text}\n' for text in lists.get('ruled-out') or [])}


def moment(text): return datetime.datetime.strptime(f'{YEAR}-{text}', '%Y-%m-%d %H:%M')


def evidence(batch, since, can_read_windows):
    parts = [f"# {s['title']}（从 {since} 起）\n{s['text'].strip()}" for s in batch['sources'] if can_read_windows or s['title'] != WINDOWS]
    return '\n\n'.join(parts)


def set_clock():
    """datetime.now() and date.today() answer with clock['now'] from here on."""
    clock, real_datetime, real_date = {'now': None}, datetime.datetime, datetime.date

    class Datetime(real_datetime):
        @classmethod
        def now(cls, tz=None):
            t = clock['now']; return cls(t.year, t.month, t.day, t.hour, t.minute, t.second)

    class Date(real_date):
        @classmethod
        def today(cls): return cls(clock['now'].year, clock['now'].month, clock['now'].day)
    datetime.datetime, datetime.date = Datetime, Date
    return clock


def take(file):
    """The lines of a news file without their time, and the file is used up."""
    if not file.exists(): return []
    text = file.read_text(encoding='utf-8').strip(); file.unlink()
    lines = []
    for line in text.split('\n'):
        if line.startswith('- '): lines.append(line[2:].strip())
        elif line.strip() and lines: lines[-1] += ' ' + line.strip()
        elif line.strip(): lines.append(line.strip())
    drop = lambda line: line[12:] if len(line) > 12 and line[2] == '-' and line[8] == ':' else line
    return [drop(line).strip() for line in lines]


def play(version, scenario, sample, purpose='考试', model='sonnet'):
    clock = set_clock(); clock['now'] = moment(scenario['batches'][0]['now'])
    sys.path.insert(0, str(version))
    import dayplan
    tmp = pathlib.Path(tempfile.mkdtemp(prefix='dayplan-exam-')); home, data = tmp / 'home', tmp / 'home' / 'data'
    try:
        data.mkdir(parents=True); (home / 'runners').mkdir()
        (home / 'runners' / 'exam.py').write_text(RUNNER.format(here=str(HERE)), encoding='utf-8')
        for name, text in {**lists_as_files(scenario['lists']), 'facts': scenario['facts'], 'rules': RULES, 'changes': '# 变更记录\n'}.items():
            (data / f'{name}.md').write_text(text.rstrip() + '\n', encoding='utf-8', newline='\n')
        cfg = {'data_dir': str(data), 'day_start': 4, 'runner': {'use': 'exam', 'model': model, 'sample': sample, 'purpose': purpose, 'answers': []}}
        windows, told, later, handed, log = (pathlib.Path(version) / 'sources' / 'claude_sessions.py').exists(), [], [], [], []
        since = (clock['now'] - datetime.timedelta(hours=12)).strftime('%m-%d %H:%M')
        for batch in scenario['batches']:
            clock['now'] = moment(batch['now'])
            dayplan.to_inbox(home, evidence(batch, since, windows)); since = batch['now']
            for left in (1, 0):      # a failed pass keeps its evidence and is tried again by the next run
                try: log += dayplan.judge(home, cfg) or []; break
                except Exception:
                    if not left: raise
                    cfg['runner']['sample'] = sample + 100
            cfg['runner']['sample'] = sample
            told.append(take(home / 'news.md')); later.append(take(home / 'later.md')); handed.append(take(home / 'for-agent.md'))
        lists = {f.stem: f.read_text(encoding='utf-8') for f in data.glob('*.md') if f.stem not in ('facts', 'rules')}
        threads = next((f.read_text(encoding='utf-8') for f in (*data.glob('threads.*'), *home.glob('threads.*'))), '')
        return {'told': told, 'later': later, 'handed': handed, 'lists': lists, 'log': log, 'answers': cfg['runner']['answers'], 'threads': threads}
    finally: shutil.rmtree(tmp, ignore_errors=True)


if __name__ == '__main__':
    sys.stdout.reconfigure(encoding='utf-8')
    version, file, number, sample, purpose = sys.argv[1:6]
    scenario = json.loads(pathlib.Path(file).read_text(encoding='utf-8'))[int(number)]
    print(json.dumps(play(pathlib.Path(version).resolve(), scenario, int(sample), purpose), ensure_ascii=False))
