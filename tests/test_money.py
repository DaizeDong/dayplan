"""Bookkeeping from made up notices, offline: python -X utf8 tests/test_money.py"""
import contextlib, datetime as dt, io, pathlib, shutil, sys, tempfile
from email.message import EmailMessage

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from money import cli, ledger, mail

BOX = 'lin@example.com'


def notice(sender, subject, body, n=[0]):
    n[0] += 1; m = EmailMessage()
    m['From'], m['Subject'], m['Date'], m['Message-ID'] = f'Notice <{sender}>', subject, 'Sat, 05 Jan 2030 12:00:00 +0000', f'<{n[0]}@example.com>'
    m.set_content(''.join(f'<div>{x}</div>' for x in body.strip().split('\n')), subtype='html')
    return m.as_bytes()


BOFA, FI, VENMO, BN = 'alerts@ealerts.bankofamerica.com', 'info@ether.fi', 'venmo@venmo.com', 'do-not-reply@ses.binance.com'
PAID = 'You paid Chen Example\n$\n1,012\n. 50\nlamp oil\nSee transaction\nTransaction details\nDate\nJan 03, 2030\nStatus\n{}\nTransaction ID\n42'
GOOD = [      # sender, subject, body, (kind, amount, currency, counterparty, account)
    (BOFA, 'Zelle® payment of $12.34 to TANG EXAMPLE has been sent', 'Zelle® payment of $12.34 to TANG EXAMPLE has been sent\nSent from account\nending in 1111', ('spend', 12.34, 'USD', 'TANG EXAMPLE', '1111')),
    (BOFA, 'Your credit card statement is available', 'Account\nAcme Card - 2222\nStatement Date\nJanuary 02, 2030\nTotal Minimum Payment Due\n$1.00\nStatement Balance\n$45.60-', ('balance', 45.6, 'USD', '', '2222')),
    (FI, 'Deposit received in your ether.fi vault', 'A deposit of 1,500.25 USDC has arrived in your ether.fi vault and is ready to use.', ('transfer_in', 1500.25, 'USDC', '', 'vault')),
    (FI, 'A delayed transaction has been completed on your Ether.fi Cash account', 'Your $7.80 transaction at ACME TEA on January 4, 2030 was delayed during processing. It has now been completed and', ('spend', 7.8, 'USD', 'ACME TEA', 'card')),
    (VENMO, 'You paid Chen Example $1,012.50', PAID.format('Completed'), ('spend', 1012.5, 'USD', 'Chen Example', '')),
    (VENMO, 'Lin Example paid you $20.00', 'Lin example paid you\n$\n20\n. 00\ntea\nSee transaction\nTransaction details\nDate\nJan 05, 2030\nTransaction ID\n43', ('income', 20, 'USD', 'Lin Example', '')),
    (BN, '【币安】USD1充值成功提醒 - 2030-01-05 11:00:00 (UTC) - 2030-01-05 11:00:01 (UTC)', 'USD1充值成功\n250.5USD1的充值现已到账。 登录并核对余额。', ('transfer_in', 250.5, 'USD1', '', '')),
    (BN, '【币安】USDT 提现成功提醒 - 2030-01-05 11:00:00 (UTC) - 2030-01-05 11:00:01 (UTC)', 'USDT 提现成功\n您已成功从账户中提取 30USDT。\n提现地址 ：0xmadeupaddressbeef', ('transfer_out', 30, 'USDT', 'address ending beef', '')),
]
BAD = [      # logins, marketing, declined or unfinished payments, a stranger with a known subject
    (BOFA, 'New sign-in to Online Banking', 'A sign-in from account ending in 1111'), (BOFA, 'Earn a $200.00 bonus', 'Open an account and get $200.00'),
    (FI, 'New sign-in to your ether.fi account', 'New sign-in'), (FI, 'Get $50.00 back', 'A deposit of 100 USDC gets you $50.00'),
    (FI, 'Your transaction was declined', 'Your recent transaction at ACME TEA on January 4, 2030 was declined\n$5.00'),
    (VENMO, 'New remembered device added to your account', 'New device'), (VENMO, 'Send $5.00 and win', 'You paid nothing\n$5.00'),
    (VENMO, 'You paid Chen Example $1,012.50', PAID.format('Pending')),
    (BN, '【币安】登录IP改变提醒 192.0.2.1 - 2030-01-05 11:00:00(UTC)', '登录'), (BN, '充值 100USDT 赢好礼', '100USDT的充值现已到账'),
    (BN, '【币安】USDT 提现申请确认来自Example - 2030-01-05 11:00:00(UTC)', '提取 30USDT'),
    ('info@ether.fi.example.com', GOOD[2][1], GOOD[2][2]),
]
for sender, subject, body, want in GOOD:
    _, state, _, got = mail.book(BOX, notice(sender, subject, body))
    assert state == 'booked' and len(got) == 1 and tuple(got[0][k] for k in ('kind', 'amount', 'currency', 'counterparty', 'account')) == want, (subject, got)
for sender, subject, body in BAD:
    got = mail.book(BOX, notice(sender, subject, body))
    assert not got or got[3] == [], subject

home = pathlib.Path(tempfile.mkdtemp(prefix='dayplan-test-'))
try:
    raws = [notice(*g[:3]) for g in GOOD] + [notice(*b) for b in BAD]
    mail.fetch = lambda user, password, since, known=(): iter(raws)      # no network
    cfg = {'sources': [{'id': 'm', 'use': 'gmail', 'user': BOX, 'password': 'x'}]}

    def run(*argv):
        with contextlib.redirect_stdout(io.StringIO()) as out: cli.main(list(argv), home, cfg)
        return out.getvalue()
    first = run('sync'); before = ledger.path(home).read_bytes()
    assert len(ledger.read(home)) == len(GOOD) and '没认出 1 封：Earn a $# bonus' in first, first
    run('sync'); assert ledger.path(home).read_bytes() == before      # the same mail books nothing
    s = ledger.summary(ledger.read(home), 36500)
    assert s['spend'][0] == (('Chen Example', 'USD'), 1012.5) and s['balances'][0]['account'] == '2222', s
    assert '支出' in run('show', '--days', '36500')
    # owners: the first rule that fits decides, old entries included, and nothing is written into the ledger
    (home / 'money' / 'owners.json').write_text('[{"owner": "business", "institution": "binance", "min": 100}, {"owner": "personal", "counterparty": "(?i)^chen "}]', encoding='utf-8')
    got = {(e['institution'], e['amount']): e['owner'] for e in ledger.owned(home)}
    assert got['binance', 250.5] == 'business' and got['binance', 30] == 'unsure' and got['venmo', 1012.5] == 'personal', got
    # the panel's view of January 2030, and the daily source: it books, and reports only what falls due soon
    (home / 'money' / 'accounts.json').write_text('{"accounts": [{"id": "bofa", "name": "Acme Bank"}]}', encoding='utf-8')
    (home / 'money' / 'upcoming.json').write_text('[{"what": "Rent", "due": "2029-06-30", "every": "month", "amount": 900, "currency": "USD"}, {"what": "Old", "due": "2029-01-01"}]', encoding='utf-8')
    v = ledger.view(home, dt.datetime(2030, 1, 31))
    assert v['balances'][0]['name'] == 'Acme Bank' and v['upcoming'] == [{'what': 'Rent', 'due': '2030-02-28', 'days': 28, 'amount': 900, 'currency': 'USD', 'owner': 'unsure'}], v
    assert {'name': 'spend', 'currency': 'USD', 'amount': 1032.64} in v['months']['all']['totals'] and v['months']['personal']['spend'][0]['name'] == 'Chen Example', v
    from core import plugins
    from sources import money as source
    assert source.collect(0, {'days': 40000}, plugins.Ctx(home, cfg)).endswith('要付：Rent，900.00 USD') and ledger.path(home).read_bytes() == before
    assert 'Chen Example' not in run('show', '--days', '36500', '--owner', 'business') and ledger.path(home).read_bytes() == before

    def broken(*a, **k): raise RuntimeError('no login')
    mail.fetch = broken      # a mailbox that cannot be read must not cost the ledger
    try: run('rebuild'); raise AssertionError('no error')
    except SystemExit: assert ledger.path(home).read_bytes() == before
    print('ok: parsers, refusals, no double booking, summary, owners, panel view, daily source, failed rebuild')
finally: shutil.rmtree(home, ignore_errors=True)
