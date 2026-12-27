"""The ledger: <home>/money/ledger.jsonl, one JSON object per line, appended. docs/MONEY.md lists the fields.

`ref` names the mail an entry came from. A ref that is already in the file is never booked again.

Whose money an entry is (`owner`) is not in the file. It is worked out on every read from <home>/money/owners.json,
so a changed rule reaches old entries too.
"""
import collections, datetime as dt, json, os, pathlib, re

from core.day import locked, save_text

KINDS = ('spend', 'income', 'transfer_in', 'transfer_out', 'fee', 'refund', 'trade', 'balance')
FIELDS = ('id', 'at', 'institution', 'account', 'kind', 'amount', 'currency', 'counterparty', 'memo', 'source', 'ref')
OWNERS = ('personal', 'business', 'unsure')
EXACT = ('id', 'institution', 'account', 'kind', 'currency')


def path(home): return pathlib.Path(home) / 'money' / 'ledger.jsonl'


def read(home):
    """Every entry in file order. A line cut off by a crash is left out, so its mail is booked again."""
    out = []
    if not path(home).exists(): return out
    for line in path(home).read_text(encoding='utf-8').split('\n'):
        try: out.append(json.loads(line))
        except ValueError: pass
    return out


def rules(home):
    """The owner rules, checked: a rule with a wrong owner or an unknown key would silently file money in the wrong place."""
    f = pathlib.Path(home) / 'money' / 'owners.json'
    got = json.loads(f.read_text(encoding='utf-8')) if f.exists() else []
    for r in got:
        if r.get('owner') not in OWNERS or not set(r) <= {'owner', 'counterparty', 'min', 'max', *EXACT}: raise ValueError(f'owners.json 里有一条规则看不懂：{json.dumps(r, ensure_ascii=False)[:120]}')
    return got


def owner(e, rules):
    """The owner of the first rule that fits, else unsure. A rule fits when every key it names fits."""
    for r in rules:
        if any(k in r and r[k] != e[k] for k in EXACT): continue
        if 'counterparty' in r and not re.search(r['counterparty'], e['counterparty']): continue
        if e['amount'] < r.get('min', 0) or e['amount'] > r.get('max', float('inf')): continue
        return r['owner']
    return 'unsure'


def owned(home):
    """Every entry with its owner."""
    rs = rules(home)
    return [{**e, 'owner': owner(e, rs)} for e in read(home)]


def side(home, name, default):
    """A file the person or an agent keeps beside the ledger: accounts.json, upcoming.json."""
    f = pathlib.Path(home) / 'money' / name
    return json.loads(f.read_text(encoding='utf-8')) if f.exists() else default


def upcoming(home, today, days=45):
    """Payments from upcoming.json that fall due within `days`, soonest first. One with "every": "month" comes
    back each month on the day of its `due`; a single one stays listed for a week after its day, then goes."""
    out = []
    for u in side(home, 'upcoming.json', []):
        due = dt.date.fromisoformat(u['due'])
        if u.get('every') == 'month' and due < today:
            y, m = divmod(today.year * 12 + today.month - 1 + (due.day < today.day), 12); m += 1      # this month, or the next when the day has passed
            last = (dt.date(y + m // 12, m % 12 + 1, 1) - dt.timedelta(days=1)).day
            due = dt.date(y, m, min(due.day, last))
        if -7 <= (due - today).days <= days:
            out.append({'what': str(u['what']), 'due': str(due), 'days': (due - today).days, 'amount': u.get('amount'), 'currency': u.get('currency', ''),
                        'owner': u.get('owner') if u.get('owner') in OWNERS else 'unsure'})
    return sorted(out, key=lambda u: u['due'])


def view(home, now=None):
    """What the panel shows: the last known balance of every account, this month by owner, and what falls due."""
    now = now or dt.datetime.now(); month = now.strftime('%Y-%m')
    entries = sorted(owned(home), key=lambda e: e['at'])
    names = {a['id']: a.get('name') or a['id'] for a in side(home, 'accounts.json', {}).get('accounts', [])}
    balances, months = {}, {o: (collections.Counter(), collections.Counter()) for o in ('all', *OWNERS)}
    for e in entries:
        if e['kind'] == 'balance': balances[e['institution'], e['account'], e['currency']] = e; continue
        if e['at'][:7] != month: continue
        for o in ('all', e['owner']):
            months[o][0][e['kind'], e['currency']] += e['amount']
            if e['kind'] == 'spend': months[o][1][e['counterparty'] or '', e['currency']] += e['amount']
    row = lambda key, v: {'name': key[0], 'currency': key[1], 'amount': round(v, 8)}
    from money import pull      # a source that stopped answering marks its balances as old
    pulls = pull.health(home, now); stale = {'pull:' + p['id'] for p in pulls if p['stale']}
    return {'month': month, 'entries': len(entries), 'last': entries[-1]['at'] if entries else None,
            'balances': [{'name': names.get(e['institution'], e['institution']), 'account': e['account'], 'amount': e['amount'], 'currency': e['currency'],
                          'at': e['at'], 'memo': e['memo'], 'owner': e['owner'], 'stale': e['source'] in stale} for e in balances.values() if e['amount']],
            'pulls': pulls,
            'months': {o: {'totals': [row(k, v) for kind in KINDS for k, v in sorted(t.items()) if k[0] == kind],
                           'spend': [row(k, v) for k, v in s.most_common(10)]} for o, (t, s) in months.items()},
            'upcoming': sorted(upcoming(home, now.date()) + pull.expiring(home, now.date()), key=lambda u: u['due'])}


def fresh(entries, known=()):
    """The entries whose ref is not known yet, each once. One mail may hold several entries, told apart by id."""
    known, seen, out = set(known), set(), []
    for e in entries:
        if e['ref'] in known or e['id'] in seen: continue
        if e['kind'] not in KINDS or not (e['amount'] > 0 or e['kind'] == 'balance' and e['amount'] == 0): raise ValueError(f"bad entry from {e['source']}")
        seen.add(e['id']); out.append({k: e[k] for k in FIELDS})
    return out


def lines(entries): return ''.join(json.dumps(e, ensure_ascii=False) + '\n' for e in entries)


def append(home, entries):
    """Book new entries, oldest first. Returns the ones that were booked."""
    f = path(home); f.parent.mkdir(parents=True, exist_ok=True)
    with locked(f.parent):
        new = sorted(fresh(entries, {e['ref'] for e in read(home)}), key=lambda e: e['at'])
        if not new: return []
        torn = f.exists() and f.stat().st_size and not f.read_bytes().endswith(b'\n')
        with open(f, 'a', encoding='utf-8', newline='\n') as out:
            out.write(('\n' if torn else '') + lines(new)); out.flush(); os.fsync(out.fileno())
    return new


def replace(home, entries):
    """Write the whole ledger anew. Only an explicit rebuild calls this."""
    with locked(path(home).parent):
        new = sorted(fresh(entries), key=lambda e: e['at']); save_text(path(home), lines(new))
    return new


def summary(entries, days, now=None):
    """Totals of the last `days` days, never adding two currencies together:
    months {month: {(kind, currency): total}}, spend [((counterparty, currency), total)] with the 15 largest,
    balances: the newest balance entry per institution and account, however old it is."""
    since = ((now or dt.datetime.now()) - dt.timedelta(days=days)).isoformat()
    months, spend, balances = collections.defaultdict(collections.Counter), collections.Counter(), {}
    for e in sorted(entries, key=lambda e: e['at']):
        if e['kind'] == 'balance': balances[e['institution'], e['account'], e['currency']] = e; continue
        if e['at'] < since: continue
        months[e['at'][:7]][e['kind'], e['currency']] += e['amount']
        if e['kind'] == 'spend': spend[e['counterparty'] or '?', e['currency']] += e['amount']
    return {'months': {m: dict(c) for m, c in sorted(months.items())}, 'spend': spend.most_common(15), 'balances': [b for b in balances.values() if b['amount']]}
