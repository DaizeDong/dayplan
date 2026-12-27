"""`money pull`: balances and movements read straight from wallets, the ether.fi card, exchanges and Plaid.

What to read is <home>/money/pull.json (docs/MONEY.md shows it). How each source went last time is
<home>/money/pull-state.json: when it last worked, the last error, and where its reading stopped. The panel uses it
to mark a balance whose source no longer answers, so an old number is never shown as a new one.
"""
import datetime as dt, json, pathlib, time

from core.day import save_text
from money import chain, exchanges, ledger, plaid

STALE_HOURS = 36


def config(home):
    f = pathlib.Path(home) / 'money' / 'pull.json'
    return json.loads(f.read_text(encoding='utf-8')) if f.exists() else {}


def state_path(home): return pathlib.Path(home) / 'money' / 'pull-state.json'
def state(home):
    f = state_path(home)
    return json.loads(f.read_text(encoding='utf-8')) if f.exists() else {}


notes, expiry = {}, {}      # source id -> a remark for the panel, such as rights that could not be checked; the day its key expires


def sources(home, ctx):
    """(source id, display name, reader) for everything pull.json names. A reader takes the saved cursor and returns
    (balances [(account, currency, amount)], entries, cursor)."""
    cfg, out = config(home), []
    key = lambda ref: ctx.secret(ref)
    keys = {'etherscan': key(cfg['etherscan'])} if cfg.get('etherscan') else {}
    for w in cfg.get('wallets', []):
        out.append((f"wallet:{w['id']}", w.get('name', w['id']), w.get('institution', w['id']),
                    lambda cur, w=w: (lambda b, e, c: ([(w['id'] if w.get('kind') != 'etherfi' else a, ccy, v) for a, ccy, v in b], e, c))(*chain.read(w, keys, cur))))
    for x in cfg.get('exchanges', []):
        kind = exchanges.KINDS[x.get('use', x['id'])]
        def run(cur, x=x, kind=kind, sid=f"exchange:{x['id']}"):
            rec = x.get('keys', f"cv://money-{x['id']}")
            try: got = {f: key(f'{rec}/{f}') for f in kind.fields}
            except Exception: raise Waiting(f"金库里还没有 {rec[5:]} 的只读密钥")
            ex = kind(got, x.get('via'), x['id'], x.get('host')); ex.check(); notes[sid] = '这家查不到密钥的权限，建密钥时请只勾读取' if ex.unverified else ''; expiry[sid] = ex.expires
            since = float(cur) if cur else time.time() - 89 * 86400
            return list(ex.balances()), list(ex.flows(since)), time.time() - 3 * 86400
        out.append((f"exchange:{x['id']}", x.get('name', x['id']), x['id'], run))
    p = cfg.get('plaid')
    if p:
        for item in plaid.items(home):
            def run(cur, item=item):
                return plaid.read(item, {'client_id': key(p['client_id']), 'secret': key(p['secret'])}, key(item['token']), cur)
            out.append((f"plaid:{item['item_id'][-12:]}", item['institution'], f"plaid:{item['institution'] or item['item_id'][-6:]}", run))
    return out


class Waiting(RuntimeError):
    """The person has not handed over what this source needs yet. Shown as waiting, not as broken."""


def snapshot(sid, institution, balances, old, now):
    """Balance entries worth booking: a changed amount, one not booked for 20 hours, and a 0 for an account of this
    source that is gone, so it stops showing its last amount."""
    latest = {}
    for e in old:
        if e['kind'] == 'balance' and e['source'] == f'pull:{sid}': latest[e['account'], e['currency']] = e
    seen, out, stamp = set(), [], now.strftime('%Y%m%d%H%M')
    rows = {}
    for account, currency, amount in balances: rows[account, currency] = rows.get((account, currency), 0) + (amount if amount > 1e-9 else 0)
    for key in set(latest) - set(rows):
        if latest[key]['amount']: rows[key] = 0
    for (account, currency), amount in rows.items():
        last = latest.get((account, currency))
        if not last and not amount: continue
        if last and abs(last['amount'] - amount) <= max(1e-9, abs(amount) * 1e-3) and now - dt.datetime.fromisoformat(last['at']) < dt.timedelta(hours=20): continue
        ref = f'pull-{sid}-{account}-{currency}-{stamp}-{amount:.10g}'
        out.append({'id': ref, 'at': now.isoformat(timespec='seconds'), 'institution': institution, 'account': account, 'kind': 'balance', 'amount': round(amount, 10),
                    'currency': currency, 'counterparty': '', 'memo': 'read by pull', 'source': f'pull:{sid}', 'ref': ref})
    return out


def keep_junk(home, entries):
    """Address poisoning and crumbs go to money/junk.jsonl, apart from the ledger, so they can be looked at but are never counted."""
    f = pathlib.Path(home) / 'money' / 'junk.jsonl'
    known = {json.loads(l)['ref'] for l in f.read_text(encoding='utf-8').splitlines() if l.strip()} if f.exists() else set()
    new = [e for e in entries if e['ref'] not in known]
    if new:
        with open(f, 'a', encoding='utf-8', newline='\n') as out: out.write(''.join(json.dumps({k: e[k] for k in ledger.FIELDS}, ensure_ascii=False) + '\n' for e in new))


def pull(home, ctx, only=None, say=print):
    st, booked = state(home), 0
    try: found = sources(home, ctx)
    except Exception as e: say(f'money/pull.json 用不了：{type(e).__name__} {str(e)[:120]}'); return 0
    for sid, name, institution, run in found:
        if only and only not in sid: continue
        now = dt.datetime.now().replace(microsecond=0); s = st.setdefault(sid, {})
        s.update(name=name, at=now.isoformat())
        try:
            balances, entries, cursor = run(s.get('cursor'))
            for e in entries:
                if e.get('alert') and e['ref'] not in {x['ref'] for x in s.get('alerts', [])}:
                    s.setdefault('alerts', []).append({'ref': e['ref'], 'at': e['at'], 'currency': e['currency'], 'to': e['counterparty']})
                    say(f"{name}：有一笔 {e['currency']} 转去了 {e['counterparty']}，这个地址和常用地址首尾一样，可能是转错到仿冒地址了")
            junk = [e for e in entries if e.get('junk')]
            if junk: keep_junk(home, junk)
            new = ledger.append(home, snapshot(sid, institution, balances, ledger.read(home), now) + [e for e in entries if not e.get('junk')])
            s.update(ok=True, last_ok=now.isoformat(), error='', waiting=False, cursor=cursor, note=notes.get(sid, ''), expires=expiry.get(sid)); booked += len(new)
            say(f'{name}：读到了，{len([b for b in balances if b[2] > 1e-9])} 个余额，新记 {len(new)} 笔')
        except Waiting as e: s.update(ok=False, waiting=True, error=str(e)); say(f'{name}：等着，{e}')
        except exchanges.Refused as e: s.update(ok=False, waiting=False, error=str(e)); say(f'{name}：拒绝使用，{e}')
        except plaid.LoginNeeded as e: s.update(ok=False, waiting=False, error=f'要在连接页里重新登录一次（{e}）'); say(f'{name}：要重新登录')
        except Exception as e: s.update(ok=False, waiting=False, error=f'{type(e).__name__} {str(e)[:160]}'); say(f'{name}：没读成，{type(e).__name__} {str(e)[:120]}')
        save_text(state_path(home), json.dumps(st, ensure_ascii=False, indent=1))
    return booked


def alerts(home):
    """Every payment out that went to a look alike address, with the name of its wallet. Never cleared by a run."""
    return [{**a, 'name': s.get('name', sid)} for sid, s in sorted(state(home).items()) for a in s.get('alerts', [])]


def expiring(home, today, days=7):
    """Keys that stop working within `days`, as payments due are listed: the panel and the daily source show them once a day."""
    out = []
    for sid, s in sorted(state(home).items()):
        if not s.get('expires'): continue
        left = (dt.date.fromisoformat(s['expires']) - today).days
        if left <= days: out.append({'what': f"{s.get('name', sid)} 的只读密钥到期，重建一把", 'due': s['expires'], 'days': left, 'amount': None, 'currency': '', 'owner': 'unsure', 'key': True})
    return out


def health(home, now=None):
    """Per source: is it working, and is its newest balance still current. For the panel."""
    now = now or dt.datetime.now(); out = []
    for sid, s in sorted(state(home).items()):
        last = dt.datetime.fromisoformat(s['last_ok']) if s.get('last_ok') else None
        out.append({'id': sid, 'name': s.get('name', sid), 'ok': bool(s.get('ok')), 'waiting': bool(s.get('waiting')), 'error': s.get('error', ''), 'note': s.get('note', ''), 'alerts': s.get('alerts', []),
                    'last_ok': s.get('last_ok'), 'stale': not s.get('ok') or not last or now - last > dt.timedelta(hours=STALE_HOURS)})
    return out
