"""What is known about each item, so that a message which only says "make it Friday" still finds the item it means.

One file beside the lists, threads.json:

    {"threads": [{"line": "03-08 sign the lease: ...",      the list line exactly as it stands; it ties a thread to its item
                  "names": ["the flat papers"],             what else people call it
                  "facts": ["03-05 WeChat Chen: ..."],      one sentence each, oldest first
                  "told": ["03-05 09:30 ..."],              what the person was already told about it
                  "handed": ["03-05 09:30｜读｜...｜..."],   what an agent was already handed: when, kind, step, source
                  "closed": "03-09"}],                      when it left the lists; kept two weeks for late messages
     "loose": ["03-05 WeChat Zhou: ..."]}                   what fits no item yet: half of an arrangement, who does what

The lists stay the truth about what is open. A line the person writes, edits or ticks by hand is picked up here.
"""
import datetime as dt, difflib, json, pathlib, re

from . import store
from .day import Days, read_text, save_text

FILE = 'threads.json'
KEEP_DAYS, FACTS, TOLD, LOOSE = 14, 8, 3, 40


def day_of(text, today):
    """The date a line starts with, as the one nearest to today; None when it has none."""
    try: d = dt.datetime.strptime(f'{today.year}-{text[:5]}', '%Y-%m-%d').date()
    except ValueError: return None
    return min((d.replace(year=today.year + k) for k in (-1, 0, 1) if (d.month, d.day) != (2, 29)), key=lambda x: abs(x - today), default=d)


DATED = re.compile(r'(?:约 )?\d\d-\d\d(?: (\d\d:\d\d))?(?: ?(前|后|起|那周起|到 \d\d-\d\d))?\s*')


def ahead(root, days, now=None):
    """What the person's own list holds for the coming days, soonest first: (date, 'HH:MM' or '', True when it is a deadline
    and not an appointment, its title, the line). Overdue lines come too. What others have to do, and what merely begins on a date, is left out."""
    now, out = now or dt.datetime.now(), []
    for section, _, ticked, text in Days(root).backlog():
        m = DATED.match(text)
        if ticked or not m or '等别人' in section or m[2] in ('后', '起', '那周起'): continue
        day = day_of(text.removeprefix('约 '), now.date())
        if day and day <= now.date() + dt.timedelta(days=days): out.append((day, m[1] or '', not m[1] or m[2] == '前', text[m.end():].split('：')[0].strip(), text))
    return sorted(out, key=lambda x: (x[0], x[1] or '24:00'))


class Threads:
    def __init__(self, root, now=None):
        self.root, self.now = pathlib.Path(root), now or dt.datetime.now()
        try: data = json.loads(read_text(self.root / FILE))
        except (FileNotFoundError, ValueError): data = {}
        self.all, self.loose = data.get('threads', []), data.get('loose', [])
        self.follow_lists()

    def save(self):
        save_text(self.root / FILE, json.dumps({'threads': self.all, 'loose': self.loose}, ensure_ascii=False, indent=1))

    def follow_lists(self):
        """Every open line has a thread, and a thread whose line is gone is closed. A line the person reworded keeps its thread."""
        today, lines = self.now.date(), [store.ITEM.match(line)[3] for _, line in store.view(self.root)[1].values()]
        known = {t['line']: t for t in self.all if not t.get('closed')}
        gone = [t for line, t in known.items() if line not in lines]
        for line in lines:
            if line in known: continue
            alike = [t for t in gone if difflib.SequenceMatcher(None, store.title(t['line']), store.title(line)).ratio() > 0.6]
            if alike: alike[0]['line'] = line; gone.remove(alike[0])
            else: self.all.append({'line': line})
        for t in gone: t['closed'] = f'{today:%m-%d}'
        fresh = lambda text: (d := day_of(text, today)) is None or today - d <= dt.timedelta(days=KEEP_DAYS)
        self.all = [t for t in self.all if not t.get('closed') or fresh(t['closed'])]
        self.loose = [f for f in self.loose if fresh(f)][-LOOSE:]

    def of(self, line): return next((t for t in self.all if t['line'] == line and not t.get('closed')), None)

    def closed(self): return [t for t in self.all if t.get('closed')]

    @staticmethod
    def story(t):
        """The lines shown under an item."""
        out = ['又叫：' + '、'.join(t['names'])] if t.get('names') else []
        return out + ['来历 ' + f for f in t.get('facts', [])] + ['已提醒 ' + x for x in t.get('told', [])]

    def learn(self, t, fact, names=()):
        """Add one sentence and other names to a thread. t is None for what fits no item yet."""
        if t is None:
            if fact not in self.loose: self.loose.append(fact)
            return
        facts = t.setdefault('facts', [])
        if fact not in facts: facts.append(fact); del facts[:-FACTS]
        for name in names:
            if name and name not in t.setdefault('names', []): t['names'].append(name)

    def tell(self, t, text):
        t['told'] = (t.get('told', []) + [f'{self.now:%m-%d %H:%M} {text}'])[-TOLD:]
