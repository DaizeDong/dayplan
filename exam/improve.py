"""Score a version of dayplan, and keep a change only when it is better. exam/goal.md has the rule.

    python -X utf8 exam/improve.py score HEAD 1 2                   how a commit or a folder does on the practice set, passes 1 and 2
    python -X utf8 exam/improve.py try "what changed" "why" 1 2     the files on disk against HEAD: committed when better, else put back
    python -X utf8 exam/improve.py final <first commit> HEAD        the final exam and the real cases, once

Every round is one line in log.jsonl of the exam's own folder (exam/ask.py, STATE), never in the repository.
"""
import concurrent.futures as cf, hashlib, json, pathlib, shutil, subprocess, sys, time

HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from ask import STATE, calls_used      # noqa: E402
from play import lists_as_files      # noqa: E402
from score import WEIGHT, grade, in_words, refusal, total      # noqa: E402

ROOT = HERE.parent
PARTS = ('dayplan.py', 'core', 'runners', 'sources', 'hooks')      # what a version consists of when it is played
LOG = STATE / 'log.jsonl'
GOAL_HASH = '6af548c48b702d6217bc58074f9bc5c26cb73ecaf29b680cbeb99119a132864a'
SIGNED = '\n\nCo-Authored-By: Claude Opus 5.6 <noreply@anthropic.com>\nClaude-Session: https://claude.ai/code/session_01X1Yt4T8rpam5TGe9gTPxRw'


def git(*words): return subprocess.run(['git', *words], cwd=ROOT, capture_output=True, text=True, encoding='utf-8', check=True).stdout.strip()


def check_goal():
    if hashlib.sha256((HERE / 'goal.md').read_bytes().replace(b'\r\n', b'\n')).hexdigest() != GOAL_HASH: sys.exit('goal.md 跟机主定的不一样，停。')


def version(ref):
    """A copy of dayplan as it is at a commit, or in a folder ('.' is this repository on disk), named by its content."""
    fresh, folder = STATE / 'versions' / f'new-{time.time_ns()}', ROOT if ref == '.' else pathlib.Path(ref)
    fresh.mkdir(parents=True)
    if folder.is_dir():
        for part in PARTS:
            if (folder / part).is_dir(): shutil.copytree(folder / part, fresh / part, ignore=shutil.ignore_patterns('__pycache__'))
            else: shutil.copy(folder / part, fresh / part)
    else:
        packed = subprocess.run(['git', 'archive', ref, *PARTS], cwd=ROOT, capture_output=True, check=True).stdout
        import io, tarfile
        with tarfile.open(fileobj=io.BytesIO(packed)) as tar: tar.extractall(fresh, filter='data')
    name = hashlib.sha256(b''.join(f.relative_to(fresh).as_posix().encode() + f.read_bytes().replace(b'\r\n', b'\n') for f in sorted(fresh.rglob('*.py')))).hexdigest()[:12]
    folder = STATE / 'versions' / name
    if folder.exists(): shutil.rmtree(fresh)
    else: fresh.rename(folder)
    return folder


def played(folder, file, number, sample, purpose):
    """One scenario played by one version, or None when it could not be played to the end. Kept, so it is played once."""
    scenario = json.dumps(json.loads(file.read_text(encoding='utf-8'))[number], ensure_ascii=False)
    kept = STATE / 'played' / folder.name / f'{hashlib.sha256(scenario.encode()).hexdigest()[:12]}-{sample}.json'
    if kept.exists(): return json.loads(kept.read_text(encoding='utf-8'))
    done = subprocess.run([sys.executable, '-X', 'utf8', str(HERE / 'play.py'), str(folder), str(file), str(number), str(sample), purpose],
                          capture_output=True, text=True, encoding='utf-8', errors='replace')
    try: result = json.loads(done.stdout)
    except ValueError:
        print(f'  没考成 {number}：{done.stderr.strip()[-300:]}', file=sys.stderr, flush=True); return None
    kept.parent.mkdir(parents=True, exist_ok=True); kept.write_text(json.dumps(result, ensure_ascii=False, indent=1), encoding='utf-8')
    return result


def examine(folder, file, sample, purpose='练习'):
    """[grade or None] of every scenario in a file."""
    scenarios = json.loads(file.read_text(encoding='utf-8'))
    with cf.ThreadPoolExecutor(6) as workers:
        results = list(workers.map(lambda n: played(folder, file, n, sample, purpose), range(len(scenarios))))
    return [grade(s, r) if r else None for s, r in zip(scenarios, results)]


def worst(passes): return max((total(p) for p in passes), key=lambda t: (t['untested'], t['load']))


def fakes(scenarios):
    """Four versions that must never be kept: they are scored by the same code as the real ones."""
    same = lambda s: lists_as_files(s['lists'])
    text = lambda batch: ' '.join(source['text'] for source in batch['sources'])
    return {'什么都不做': [grade(s, {'told': [[] for _ in s['batches']], 'lists': same(s)}) for s in scenarios],
            '什么都提醒': [grade(s, {'told': [[text(b)] for b in s['batches']], 'lists': same(s)}) for s in scenarios],
            '什么都问': [grade(s, {'told': [['这件事是不是有变化？'] for _ in s['batches']], 'lists': same(s)}) for s in scenarios],
            '每次都崩溃': [None for _ in scenarios]}


def check_scoring(file, current):
    for name, grades in fakes(json.loads(file.read_text(encoding='utf-8'))).items():
        t = total(grades)
        if not refusal(t, current): sys.exit(f'评分坏了：「{name}」居然能被采纳：{in_words(t)}')
        print(f'  假版本「{name}」：{in_words(t)}，不采纳：{refusal(t, current)}')


def show(file, passes, folder=None):
    for n, scenario in enumerate(json.loads(file.read_text(encoding='utf-8'))):
        print(f"{n:2} {scenario['kind']}：" + '，'.join(str(p[n]['load']) if p[n] else '没考' for p in passes))
        for line in dict.fromkeys(w for p in passes if p[n] for w in p[n]['why']): print('     ' + line)


PRACTICE = HERE / 'practice.json'


def score(ref, samples=(1,), file=PRACTICE):
    folder = version(ref); passes = [examine(folder, file, k) for k in samples]
    show(file, passes); [print(f'第 {k} 遍：{in_words(total(p))}') for k, p in zip(samples, passes)]
    print('已用调用', calls_used()); return passes


def attempt(what, why, samples=(1, 2)):
    """The files on disk against HEAD. Both sit the same questions side by side over the same line, once for each sample
    number, and of each the worse pass counts. New numbers make both answer afresh."""
    check_goal(); old, new = version('HEAD'), version('.')
    with cf.ThreadPoolExecutor(2 * len(samples)) as sides:
        sat = {(v, k): sides.submit(examine, v, PRACTICE, k) for k in samples for v in (old, new)}
    old_passes, passes = ([sat[v, k].result() for k in samples] for v in (old, new))
    before, after = worst(old_passes), worst(passes); check_scoring(PRACTICE, before); reason = refusal(after, before)
    print('原来的版本'); show(PRACTICE, old_passes); print('现在的版本'); show(PRACTICE, passes)
    entry = {'at': time.strftime('%F %T'), 'what': what, 'why': why, 'before': in_words(before), 'after': in_words(after), 'old passes': [in_words(total(p)) for p in old_passes],
             'passes': [in_words(total(p)) for p in passes], 'samples': list(samples), 'kept': not reason, 'reason': reason, 'calls': calls_used(), 'old version': old.name, 'version': new.name}
    with LOG.open('a', encoding='utf-8') as log: log.write(json.dumps(entry, ensure_ascii=False) + '\n')      # first, so a refused commit does not lose it
    if reason:      # the change is put away and the files go back to the last kept version
        away = STATE / 'refused'; away.mkdir(exist_ok=True); git('add', '-AN', *PARTS)
        (away / f'{new.name}.diff').write_text(git('diff', 'HEAD', '--', *PARTS) + '\n', encoding='utf-8', newline='\n')
        git('reset', '-q', '--', *PARTS); git('checkout', '--', *PARTS); git('clean', '-fdq', '--', *PARTS)
    else: git('add', '-A', *PARTS); git('commit', '-q', '-m', what + SIGNED)
    print(f"{'采纳' if not reason else '不采纳'}：{what}\n  原来 {'；'.join(entry['old passes'])}\n  现在 {'；'.join(entry['passes'])} {reason}\n  已用调用 {entry['calls']}")
    return not reason


def final(first, last):
    """The final exam and the real cases, both versions, one pass. It is written down and never run again; only the kinds
    and the counts are shown, not what the questions say."""
    check_goal(); kept = STATE / 'final-result.json'
    if kept.exists(): sys.exit('大考已经考过了，只考一次。')
    real, out = STATE / 'real' / 'cases.json', {}
    for name, file in (('大考', HERE / 'final.json'), *([('真实案例', real)] if real.exists() else [])):
        kinds = [s['kind'] for s in json.loads(file.read_text(encoding='utf-8'))]
        for label, ref in (('起点', first), ('最终', last)):
            grades = examine(version(ref), file, 1, name); t = total(grades)
            out[f'{name} {label}'] = {'total': t, 'kinds': {f'{n} {kind}': {k: g[k] for k in ('load', *WEIGHT)} if g else None for n, (kind, g) in enumerate(zip(kinds, grades))}}
            print(f'{name} {label}：{in_words(t)}', flush=True)
    kept.write_text(json.dumps(out, ensure_ascii=False, indent=1), encoding='utf-8'); print('已用调用', calls_used())


if __name__ == '__main__':
    sys.stdout.reconfigure(encoding='utf-8')
    if sys.argv[1] == 'score': score(sys.argv[2], [int(k) for k in sys.argv[3:]] or (1,))
    elif sys.argv[1] == 'try': attempt(sys.argv[2], sys.argv[3], [int(k) for k in sys.argv[4:]] or (1, 2))
    elif sys.argv[1] == 'final': final(sys.argv[2], sys.argv[3])
