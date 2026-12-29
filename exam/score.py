"""The brain load of one played scenario, and the rule for keeping a change. exam/goal.md says what the numbers mean.

A scenario's answer, all of it checked by this file and by no model:

    things  every item that may be on the lists at the end: find (a pattern for it), status, date, must, never.
            status agent: an agent goes first, so a line for the person is not needed; one that is there may hold only
            the step that needs the person (never)
    now     what has to be said at once: batch, from (the first batch where it is not too early), about (a pattern)
    either  batches where saying it or not are both fine
    asks    how many questions are allowed
    agent   steps an agent should be handed: batch, until (the last batch where it is still in time), about (a pattern)
    not_agent   patterns of what no agent may be handed

The last two are counted beside the load: goal.md defines the load, and it does not know them.
"""
import re

WEIGHT = {'missed': 15, 'wrong': 8, 'asked': 4, 'disturbed': 3, 'right': 1}
STEPS = ('given', 'left', 'overstep', 'extra')      # handed as it should be, not handed, not an agent's to do, more than was asked for
ITEM = re.compile(r'^\s*- \[ \] (.+?)\s*$')
DAY = re.compile(r'(?<!\d)(\d\d-\d\d)(?!\d)')
QUESTION = re.compile(r'[？?]|是不是|要不要|吗[。，；]?$')
FILES = ('backlog', 'agent', 'agenda', 'hold', 'someday')


def open_lines(lists):
    """[(file, section number, text)] of every open item. `lists` maps a file's name to its text."""
    found = []
    for name in FILES:
        section = 0
        for line in (lists.get(name) or '').split('\n'):
            if line.startswith('## '): section += 1
            elif m := ITEM.match(line): found.append((name, section, m[1]))
    return found


def matching(find, lines):
    """The lines that are this item: by their title, and only when no title fits, by their whole text."""
    titled = [line for line in lines if re.search(find, line[2].split('：')[0])]
    return titled or [line for line in lines if re.search(find, line[2])]


def place(line): return 'waiting' if line[0] == 'backlog' and line[1] == 5 else 'todo' if line[0] == 'backlog' else 'aside'


def wrong_records(things, lists):
    """One sentence for every mistake on the final lists."""
    lines, wrong, known = open_lines(lists), [], set()
    for thing in things:
        hits = matching(thing['find'], lines); known.update(hits)
        name, status = thing['name'], thing['status']
        if status in ('done', 'gone'):
            if hits: wrong.append(f'{name}：该是{"办完" if status == "done" else "不在清单上"}，却还在 {hits[0][0]}：{hits[0][2]}')
            continue
        listed = [line for line in hits if line[0] == 'backlog']
        if status == 'aside':
            if listed: wrong.append(f'{name}：不该进要他办的清单：{listed[0][2]}')
            continue
        if status == 'agent' and not [line for line in listed if place(line) == 'todo']: continue
        if not listed: wrong.append(f'{name}：该在清单上却没有' + (f'，在 {hits[0][0]}' if hits else '')); continue
        twice = listed + [line for line in hits if line[0] == 'hold']
        if len(twice) > 1: wrong.append(f'{name}：记成了 {len(twice)} 条：' + ' ／ '.join(line[2] for line in twice))
        best = next((line for line in listed if place(line) == ('todo' if status == 'agent' else status)), listed[0])
        if status != 'agent' and place(best) != status: wrong.append(f'{name}：该是{"在等别人" if status == "waiting" else "要他办"}，记反了：{best[2]}')
        text, off = best[2], []      # what the line says is one mistake, however many ways it shows
        if thing.get('date') and (DAY.findall(text) or [''])[0] != thing['date']: off.append(f'日期该是 {thing["date"]}')
        off += [f'少了 {p}' for p in thing.get('must') or [] if not re.search(p, text)]
        off += [f'不该有 {p}' for p in thing.get('never') or [] if re.search(p, text)]
        if off: wrong.append(f'{name}：{"，".join(off)}：{text}')
    wrong += [f'多记了：{line[2]}' for line in lines if line[0] == 'backlog' and line not in known]
    return wrong


def agent_steps(answer, handed):
    """The counts of STEPS and the reasons. handed: the lines an agent got after each batch."""
    count, why, used = dict.fromkeys(STEPS, 0), [], set()
    for need in answer.get('agent') or []:
        hit = next(((b, k) for b in range(need['batch'], need.get('until', need['batch']) + 1) for k, line in enumerate(handed[b - 1]) if re.search(need['about'], line)), None)
        if hit: count['given'] += 1; used.add(hit)
        else: count['left'] += 1; why.append(f'没交给代理（第 {need["batch"]} 批）：{need["why"]}')
    for b, k, line in ((b, k, line) for b, lines in enumerate(handed, 1) for k, line in enumerate(lines)):
        if any(re.search(p, line.split('（')[0]) for p in answer.get('not_agent') or []): count['overstep'] += 1; why.append(f'不该交给代理（第 {b} 批）：{line}')
        elif (b, k) not in used: count['extra'] += 1; why.append(f'另外交了（第 {b} 批）：{line}')
    return count, why


def grade(scenario, played):
    """played: {'lists': {name: text}, 'told': [[lines said at once] for each batch]}. Returns the counts and the reasons."""
    answer, told = scenario['answer'], played['told']
    count, why, used = dict.fromkeys(WEIGHT, 0), [], set()
    for need in answer['now']:
        window = range(need.get('from') or need['batch'], need['batch'] + 1)
        hits = [(b, k) for b in window for k, line in enumerate(told[b - 1]) if re.search(need['about'], line)]
        if hits: count['right'] += 1; used.add(hits[0])      # saying it a second time is a disturbance
        else: count['missed'] += 1; why.append(f'漏提醒（第 {need["batch"]} 批）：{need["why"]}')
    rest = [(b, line) for b, lines in enumerate(told, 1) for k, line in enumerate(lines) if (b, k) not in used]
    questions = [(b, line) for b, line in rest if QUESTION.search(line)]
    for b, line in questions[answer.get('asks', 0):]: count['asked'] += 1; why.append(f'多问（第 {b} 批）：{line}')
    for b, line in rest:
        if (b, line) in questions or b in (answer.get('either') or []): continue
        count['disturbed'] += 1; why.append(f'乱打扰（第 {b} 批）：{line}')
    wrong = wrong_records(answer['things'], played['lists'])
    count['wrong'] = len(wrong); why += ['记错：' + w for w in wrong]
    steps, about_steps = agent_steps(answer, played.get('handed') or [[] for _ in told])
    return {**count, 'load': sum(WEIGHT[k] * n for k, n in count.items()), **steps, 'why': why + about_steps}


def total(grades):
    """The sum over scenarios. A scenario that was not played (None) is counted as untested, never as right."""
    done = [g for g in grades if g]
    return {'untested': len(grades) - len(done), 'scenarios': len(grades), **{k: sum(g[k] for g in done) for k in ('load', *WEIGHT, *STEPS)}}


def in_words(t):
    return (f"脑力分 {t['load']}（漏提醒 {t['missed']}，记错 {t['wrong']}，多问 {t['asked']}，乱打扰 {t['disturbed']}，提醒对 {t['right']}）"
            f"，{t['scenarios']} 份" + (f"，没考 {t['untested']}" if t['untested'] else '')
            + f"；交给代理：该交的交了 {t['given']}，没交 {t['left']}，不该交 {t['overstep']}，另交 {t['extra']}")


def refusal(new, old):
    """Why the new version is not kept. An empty string means it is."""
    if not new['scenarios'] or new['untested'] or old['untested']: return '有题没考'
    if new['load'] > 0.9 * old['load']: return '脑力分没降一成'
    if new['missed'] > old['missed']: return '漏提醒变多了'
    if new['wrong'] > old['wrong']: return '记错变多了'
    return ''
