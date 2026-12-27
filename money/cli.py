"""`dayplan.py money sync | show | rebuild`: books from e-mail notices. docs/MONEY.md has the details."""
import argparse, collections, datetime as dt, imaplib, re, time

from core import plugins
from money import ledger, mail, plaid, pull

FIRST, OVERLAP = 90, 3      # days read on the first run; days read again on every later one
NAMES = {'spend': '支出', 'income': '收入', 'transfer_in': '转入', 'transfer_out': '转出', 'fee': '手续费', 'refund': '退款', 'trade': '兑换', 'balance': '余额'}


def gather(home, cfg, since, known=()):
    """(entries, counts {institution: Counter}, unknown {institution: Counter of subjects}) from every mailbox. One
    mailbox that cannot be read stops the run before anything is booked: the next start is worked out from the
    newest entry, so booking only part would lose the rest."""
    ctx, entries, counts, unknown = plugins.Ctx(home, cfg), [], collections.defaultdict(collections.Counter), collections.defaultdict(collections.Counter)
    boxes = {s['user']: s for s in cfg.get('sources', []) if s.get('use') == 'gmail' and s.get('enabled', True)}
    if not boxes: raise SystemExit('config.json 里没有接入 gmail 信箱')
    for user, s in boxes.items():
        try:
            for raw in mail.fetch(user, ctx.secret(s['password']), since, known): tally(user, raw, known, entries, counts, unknown)
        except (OSError, RuntimeError, imaplib.IMAP4.error) as e: raise SystemExit(f'{user} 没读成，这次什么都没记：{str(e)[:160]}')
    return entries, counts, unknown


def tally(user, raw, known, entries, counts, unknown):
    got = mail.book(user, raw)
    if not got: return
    name, state, subject, new = got
    if mail.ref_of(user, mail.email.message_from_bytes(raw)) in known: state, new = 'known', []
    counts[name]['mails'] += 1; counts[name][state] += 1; entries += new
    if state == 'unknown': unknown[name][re.sub(r'\d[\d:.,-]*', '#', subject)[:100]] += 1


def report(new, counts, unknown):
    booked = collections.Counter(e['institution'] for e in new)
    for name, *_ in mail.PARSERS:
        c = counts[name]
        print(f"{name}：看了 {c['mails']} 封，新记 {booked[name]} 笔，以前记过 {c['known']} 封，与记账无关 {c['ignored']} 封，没认出 {c['unknown']} 封")
        for subject, n in unknown[name].most_common(): print(f'    没认出 {n} 封：{subject}')


def sync(home, cfg, days=None):
    old = ledger.read(home)
    if days: since = time.time() - days * 86400
    elif old: since = min(dt.datetime.fromisoformat(max(e['at'] for e in old)).timestamp(), time.time()) - OVERLAP * 86400
    else: since = time.time() - FIRST * 86400
    entries, counts, unknown = gather(home, cfg, since, {e['ref'] for e in old})
    report(ledger.append(home, entries), counts, unknown)


def rebuild(home, cfg, days=None):
    """Read again at least as far back as the ledger goes, then replace it. The old one stays until the mail is read."""
    old = ledger.read(home)
    since = time.time() - (days or FIRST) * 86400
    if old: since = min(since, dt.datetime.fromisoformat(min(e['at'] for e in old)).timestamp() - OVERLAP * 86400)
    entries, counts, unknown = gather(home, cfg, since)
    report(ledger.replace(home, entries), counts, unknown)


def money(x, currency): return f'{x:,.2f} {currency}' if currency in ('USD', 'EUR', 'USDC', 'USDT') else f'{x:,.8f}'.rstrip('0').rstrip('.') + f' {currency}'


OWNER_NAMES = {'personal': '个人', 'business': '生意', 'unsure': '还没分'}


def show(home, days, owner=None):
    try: entries = ledger.owned(home)
    except ValueError as e: raise SystemExit(str(e))
    count = collections.Counter(e['owner'] for e in entries)
    s = ledger.summary([e for e in entries if owner in (None, e['owner'])], days)
    print(f'最近 {days} 天（只含有邮件通知的收支，不换算币种）' + (f'，只看{OWNER_NAMES[owner]}' if owner else ''))
    print('归属：' + '，'.join(f'{OWNER_NAMES[k]} {count[k]} 笔' for k in ledger.OWNERS))
    for month, totals in s['months'].items():
        print(f'\n{month}')
        for kind in ledger.KINDS:
            parts = [money(v, c) for (k, c), v in sorted(totals.items()) if k == kind]
            if parts: print(f'  {NAMES[kind]}：' + '，'.join(parts))
    if not s['months']: print('\n这段时间没有记录')
    if s['spend']: print('\n支出最多的对象')
    for (who, c), v in s['spend']: print(f"  {who if who != '?' else '（通知没写）'}：{money(v, c)}")
    if s['balances']: print('\n通知里最近写明的余额')
    for e in s['balances']: print(f"  {e['institution']} {e['account']}：{money(e['amount'], e['currency'])}（{e['at'][:10]}，{e['memo']}）")


def positive(x):
    if int(x) < 1: raise argparse.ArgumentTypeError('天数要大于 0')
    return int(x)


def main(argv, home, cfg):
    ap = argparse.ArgumentParser(prog='dayplan.py money', description='从邮件通知记账')
    sub = ap.add_subparsers(dest='c', required=True)
    for name, text in (('sync', '读新的通知，记进账本'), ('show', '看汇总'), ('rebuild', '重读通知，换掉整个账本')):
        a = sub.add_parser(name, help=text); a.add_argument('--days', type=positive, default=FIRST if name == 'show' else None)
        if name == 'show': a.add_argument('--owner', choices=ledger.OWNERS, help='只看这一类归属')
    a = sub.add_parser('pull', help='直接读钱包、ether.fi 卡、交易所和 Plaid'); a.add_argument('--only', help='只读 id 里带这几个字的来源')
    a = sub.add_parser('plaid-link', help='在本机打开 Plaid 连接页，连一家银行'); a.add_argument('--sandbox', action='store_true', help='用 Plaid 的测试环境')
    o = ap.parse_args(argv)
    if o.c == 'show': show(home, o.days, o.owner)
    elif o.c == 'pull': pull.pull(home, plugins.Ctx(home, cfg), o.only)
    elif o.c == 'plaid-link': plaid_link(home, cfg, o.sandbox)
    else: {'sync': sync, 'rebuild': rebuild}[o.c](home, cfg, o.days)


def plaid_link(home, cfg, sandbox):
    p = pull.config(home).get('plaid')
    if not p: raise SystemExit('money/pull.json 里还没有 "plaid"：先把 Plaid 的 client_id 和 secret 存进金库，再写上它们的 cv:// 引用')
    ctx = plugins.Ctx(home, cfg); env = 'sandbox' if sandbox else p.get('env', 'production')
    keys = {'client_id': ctx.secret(p['client_id']), 'secret': ctx.secret(p['sandbox_secret' if sandbox and 'sandbox_secret' in p else 'secret'])}
    record = p.get('record', 'money-plaid-items') + ('-sandbox' if sandbox else '')
    srv, url = plaid.serve(env, keys, home, lambda field, value: plaid.vault_put(cfg['credvault'], record, field, value))
    print(f'连接页已在浏览器打开（只有这台电脑能打开）：{url}\n连完关掉页面，在这里按 Ctrl+C 结束。')
    try: srv.serve_forever()
    except KeyboardInterrupt: pass
    finally: srv.server_close()
