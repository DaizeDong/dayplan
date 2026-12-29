"""The lists: plain Markdown files a person can read and edit by hand, and the only code that changes them.

backlog.md is what the person sees; its `## ` headings are its sections. The other lists hold what must not take the
person's attention: agent.md (the agent does these), agenda.md (to talk over with partners), someday.md, hold.md
(a lead that is not proven yet). ruled-out.md lists what is never added again without newer evidence, and changes.md
gets one line for every change, newest first.
"""
import datetime as dt, os, pathlib, re

LISTS = {'backlog': 'backlog.md', 'agent': 'agent.md', 'agenda': 'agenda.md', 'someday': 'someday.md', 'hold': 'hold.md'}
LETTER = {'backlog': 'B', 'agent': 'A', 'agenda': 'G', 'someday': 'S', 'hold': 'H'}
OUT, CHANGES = 'ruled-out.md', 'changes.md'
ITEM = re.compile(r'^(\s*)- \[([ x])\] (.+?)\s*$')
MAX_ADD = 3      # new lines in backlog.md per pass; the rest go to hold.md


DATE = re.compile(r'^(?:约 )?\d\d-\d\d(?: \d\d:\d\d)?(?: ?(?:前|后|起|那周起|到 \d\d-\d\d))?\s+')      # '12-31 前 ', '约 12-26 ', '12-28 14:00 '


def title(text): return DATE.sub('', text.split('：')[0]).strip()


DAY, TO = r'\d\d-\d\d', r'(?:改|推迟|推|延期|延后|延|提前)(?:到|成|为|在)\s*'
PAST = re.compile(rf'原[定来先本]|原计划|原\s?{DAY}|本来|{TO}(?:\d|周|下|明|后)')      # words by which a part of a line says that it is history


def as_it_is_now(new, old):
    """The new text of an item in one line, without what still tells a date it had before: "原定 03-05",
    "03-05 改到 03-09". Only a part that says itself that it is history goes, since an earlier date may still be a
    deadline of something else, and only when the item got a new date. The story of the item keeps the rest."""
    new = re.sub(r'\s+', ' ', str(new)).strip(); head, colon, note = new.partition('：')
    front, days = re.search(DAY, head), set(re.findall(DAY, old))
    gone = days - {front[0] if front else ''}
    if not gone or not set(re.findall(DAY, new)) - days: return new
    gone = '(?:' + '|'.join(sorted(gone)) + ')'
    past = lambda part: re.search(gone, part) and PAST.search(part)
    trim = lambda text: re.sub(r'（[^（）]*）', lambda m: '' if past(m[0]) else m[0], re.sub(rf'(?:从|由|原[定来先本]?|本来)?\s*{gone}[^，。；（）]{{0,6}}?{TO}(?={DAY})', '', text))
    note = ''.join(part for part in re.split(r'(?<=[，。；])', trim(note)) if not past(part)).rstrip('，； ')
    return (trim(head).strip() + (colon + note if note.strip() else '')).strip()


def lines(root, name):
    p = pathlib.Path(root) / name
    return p.read_text(encoding='utf-8').split('\n') if p.exists() else []


def save(root, name, ls):
    p = pathlib.Path(root) / name
    tmp = p.with_name(f'{p.name}.{os.getpid()}.tmp')
    tmp.write_text('\n'.join(ls).rstrip('\n') + '\n', encoding='utf-8')
    os.replace(tmp, p)


SEP = ' ｜ '      # between an item and its reason, in changes.md and ruled-out.md
OLD_SEP = ' \u2014 '   # lines written before 0.1.0 use a long dash; they are still read


def ruled_out(root): return {title(l[2:].replace(OLD_SEP, SEP).split(SEP)[0]) for l in lines(root, OUT) if l.startswith('- ')}


def archive(root, day):
    from .day import locked
    with locked(root): return _archive(root, day)


def _archive(root, day):
    """Ticked lines leave backlog.md for done.md. Called once a day, so the list the person sees stays short."""
    ls = lines(root, LISTS['backlog'])
    gone = [m.group(3) for l in ls if (m := ITEM.match(l)) and m.group(2) == 'x']
    if gone:
        save(root, LISTS['backlog'], [l for l in ls if not ((m := ITEM.match(l)) and m.group(2) == 'x')])
        save(root, 'done.md', (lines(root, 'done.md') or ['# 办完的事', '']) + [f'- {day} {t}' for t in gone])
    return len(gone)


def view(root, notes=lambda text: ()):
    """Every open item with a short reference (B3, A1 ...): the text shown to the model, and ref -> (list, its line).
    notes(text) gives the lines shown under an item."""
    out, refs = [], {}
    for name, f in LISTS.items():
        n = sec = 0
        out.append(f'\n### {f}')
        for ln in lines(root, f):
            if ln.startswith('## '): sec += 1; out.append(f'{ln}   [栏 {name}:{sec}]')
            m = ITEM.match(ln)
            if m and m.group(2) == ' ':
                n += 1; refs[f'{LETTER[name]}{n}'] = (name, ln)
                out.append(f'{m.group(1)}{LETTER[name]}{n}. {m.group(3)}')
                out += [f'{m.group(1)}    {note}' for note in notes(m.group(3))]
    out.append(f'\n### {OUT}（不许再加回，除非有更新的证据）\n' + '\n'.join(l for l in lines(root, OUT) if l.startswith('- ')))
    return '\n'.join(out), refs


def apply(root, ops, refs, when=None, after=None):
    """Carry out the model's operations. Each one is checked here, so a bad answer changes nothing it should not.
    Returns the lines written to changes.md. `after` is filled with ref -> the item's text now, None when it left the lists."""
    from . import day      # the day plan and the panel change the same files, so the same lock is held here
    with day.locked(root): log, renamed = _apply(root, ops, refs, when, {} if after is None else after)
    if renamed: day.Days(root).relink(renamed)
    return log


def _apply(root, ops, refs, when, after):
    stamp = f'{when or dt.datetime.now():%m-%d %H:%M}'
    files = {n: lines(root, f) for n, f in LISTS.items()}
    before = {n: list(v) for n, v in files.items()}
    ruled, banned, log, added = lines(root, OUT), ruled_out(root), [], 0
    renamed = []      # (old text, new text) of reworded items: today's plan may point at the old one
    live = lambda: {title(m.group(3)) for ls in files.values() for m in map(ITEM.match, ls) if m and m.group(2) == ' '}

    def block(name, ln):
        """Line numbers of an item and the items indented under it; None when the person changed or ticked it meanwhile."""
        ls = files[name]
        if ln not in ls: return None
        i = ls.index(ln); deep = len(ITEM.match(ln).group(1)); j = i + 1
        while j < len(ls) and (m := ITEM.match(ls[j])) and len(m.group(1)) > deep: j += 1
        return i, j

    def put(to, new):
        name, _, sec = str(to).partition(':')
        if name not in files: raise ValueError(f'没有 {to} 这个去处')
        ls = files[name]; heads = [i for i, l in enumerate(ls) if l.startswith('## ')]
        if heads:
            k = min(max(int(sec or 2), 1), len(heads))
            end = heads[k] if k < len(heads) else len(ls)
            while end > heads[k - 1] + 1 and not ls[end - 1].strip(): end -= 1
            ls[end:end] = new
        else:
            while ls and not ls[-1].strip(): ls.pop()
            ls += new
        return name

    for op in ops:
        try:
            kind, why, ev = op.get('op'), str(op.get('why') or '').strip(), str(op.get('evidence') or '').strip()
            if not why: raise ValueError('没写原因')
            note = why + (f'（证据：{ev}）' if ev else '')
            if kind == 'add':
                text = re.sub(r'\s+', ' ', str(op['text'])).strip(); t = title(text)
                if not ev: raise ValueError('新增没有证据')
                if t in live(): raise ValueError('清单里已经有同名的')
                if t in banned and not op.get('revive'): raise ValueError('这件事已经判过不归本人或已失效')
                to = str(op.get('to') or 'hold')
                if to.startswith('backlog'):
                    if not (op.get('mine') and op.get('live')): raise ValueError('没说明为什么归本人、为什么还有效')
                    added += 1
                    if added > MAX_ADD: to = 'hold'
                put(to, [f'- [ ] {text}'])
                if op.get('ref'): after[op['ref']] = text
                log.append(f'- {stamp} [新增到 {to}] {t}{SEP}{note}')
                continue
            name, ln = refs[op['ref']]
            if name == 'closed':      # only a thread is left of it; new evidence can put it back
                if kind != 'move': raise ValueError('已经结了的事只能用 move 重新打开')
                text = as_it_is_now(op.get('text') or ln, ln)
                put(op['to'], [f'- [ ] {text}']); after[op['ref']] = text
                log.append(f"- {stamp} [重新打开到 {op['to']}] {title(text)}{SEP}{note}")
                continue
            span = block(name, ln)
            if not span: raise ValueError('这一条刚被本人改过或勾掉了')
            i, j = span; ls = files[name]; t = title(ITEM.match(ln).group(3)); now = ITEM.match(ln).group(3)
            if kind == 'close':
                if not ev: raise ValueError('关闭没有证据')
                if name == 'backlog': ls[i:j] = [re.sub(r'- \[ \]', '- [x]', x, 1) for x in ls[i:j]]
                else: del ls[i:j]
                now = None
                log.append(f'- {stamp} [办完] {t}{SEP}{note}')
            elif kind == 'drop':
                del ls[i:j]; ruled.append(f'- {stamp[:5]} {t}{SEP}{why}'); banned.add(t); now = None
                log.append(f'- {stamp} [移出] {t}{SEP}{note}')
            elif kind == 'update':
                text = as_it_is_now(op['text'], now)
                ls[i] = f'{ITEM.match(ln).group(1)}- [ ] {text}'
                renamed.append((now, text)); now = text
                log.append(f'- {stamp} [改写] {t} → {title(text)}{SEP}{note}')
            elif kind == 'move':
                moved = ls[i:j]
                if op.get('text'):
                    text = as_it_is_now(op['text'], now)
                    renamed.append((now, text)); moved[0] = f'- [ ] {text}'; now = text
                moved[0] = moved[0].lstrip()
                del ls[i:j]; put(op['to'], moved)
                log.append(f"- {stamp} [挪到 {op['to']}] {t}{SEP}{note}")
            else: raise ValueError(f'不认识的操作 {kind}')
            after[op['ref']] = now
        except (KeyError, ValueError, TypeError) as e:
            log.append(f"- {stamp} [没执行] {str(op)[:120]}{SEP}{e if isinstance(e, ValueError) else '缺少字段或引用不存在'}")
    for n, ls in files.items():
        if ls != before[n]: save(root, LISTS[n], ls)
    if ruled != lines(root, OUT): save(root, OUT, ruled)
    if log:
        ch = lines(root, CHANGES) or ['# 变更记录', '']
        at = next((i for i, l in enumerate(ch) if l.startswith('- ')), len(ch))
        ch[at:at] = log; save(root, CHANGES, ch)
    return log, renamed
