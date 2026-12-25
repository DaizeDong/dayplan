"""Money movements from e-mail notices: one small parser per institution, and the reader that feeds them.

A parser is a function (headers, text) -> list of entries. It returns [] for anything it does not positively
recognise: a wrong entry is worse than a missing one. `headers` has 'subject' and 'date' (a local datetime).
Add one with @parser(name, sender domain, ignore). `ignore` matches subjects that are known to carry no movement;
everything else a parser refuses is reported as not recognised, so a gap stays visible. docs/MONEY.md has the steps.
"""
import datetime as dt, email, email.utils, hashlib, html, imaplib, re

from sources.gmail import header

PARSERS = []      # (name, sender pattern, domain, ignore pattern, function)
USD = r'\$\s?([\d,]+\.\d{2})(?!\d)'
SINCE_FIELDS = '(BODY.PEEK[HEADER.FIELDS (DATE FROM SUBJECT MESSAGE-ID)])'


def parser(name, domain, ignore):
    def add(f):
        PARSERS.append((name, re.compile(rf'(?i)@(?:[\w-]+\.)*{re.escape(domain)}$'), domain, re.compile(ignore), f)); return f
    return add


def entry(kind, amount, currency, at, counterparty='', account='', memo=''):
    return {'at': at.replace(microsecond=0, tzinfo=None).isoformat(), 'account': account, 'kind': kind, 'amount': float(amount.replace(',', '')),
            'currency': currency, 'counterparty': counterparty.strip()[:80], 'memo': memo.strip()[:200]}


def on(text, sent):
    """The date a notice prints, such as 'Nov 5, 2030'. A notice of the same day keeps the time of its mail."""
    for form in ('%B %d, %Y', '%b %d, %Y'):
        try: d = dt.datetime.strptime(text.strip(), form)
        except ValueError: continue
        return sent if d.date() == sent.date() else d
    return sent


def find(pattern, text):
    m = re.search(pattern, text)
    return m[1].strip() if m else ''


DATE = r'([A-Z][a-z]+ \d{1,2}, \d{4})'


@parser('bofa', 'bankofamerica.com', r'(?i)^your statement is available|delivery status|My Credit|digital card|new (debit )?card|consent|zelle recipient|wire recipient'
        r'|maintenance fee|agreement|card was locked|transaction declined|important (account )?information|authorization code|appointment|requested your credit card'
        r'|balance is low|bonus expires|touch id|welcome|password|FICO|credit report|paperless|AI world|received your wire request|still pending')
def bofa(h, t):
    sub, sent = h['subject'], h['date']
    if m := re.fullmatch(rf'Zelle® payment of {USD} to (.+) has been sent', sub):
        acct = find(r'Sent from account\s+ending in (\d{4})\b', t)
        return [entry('spend', m[1], 'USD', sent, m[2], acct, 'Zelle')] if acct and f'${m[1]}' in t else []
    if sub == 'Your Zelle payment is canceled':
        m = re.search(rf'we canceled your Zelle ?® payment to (.+?) and returned the {USD} to your account ending in (\d{{4}})', t)
        return [entry('refund', m[2], 'USD', sent, m[1], m[3], 'Zelle, canceled')] if m else []
    if m := re.fullmatch(r'We sent your payment to (.+)', sub):
        x = re.search(rf'Payment date\s+{DATE}\s+Payment amount\s+{USD}', t)
        return [entry('transfer_out', x[2], 'USD', on(x[1], sent), m[1], '', 'bill payment')] if x else []
    if sub == "We've sent your wire":
        x = re.search(rf'Status\s+Sent to recipient bank\s+Recipient name\s+[^\n]+\s+Receiving bank\s+([^\n]+)\s+Total sent to recipient\s+([\d,]+\.\d\d) ([A-Z]{{3}})\s+Date sent\s+{DATE}', t)
        return [entry('transfer_out', x[2], x[3], on(x[4], sent), x[1], '', 'wire')] if x else []
    if sub == 'We received your mobile check deposit':
        x = re.search(rf'Check amount\s+{USD}\s+To\s+[^\n]*?(\d{{4}})\n', t)
        return [entry('income', x[1], 'USD', sent, '', x[2], 'check deposit')] if x else []
    if sub == 'Your credit card statement is available':
        x = re.search(rf'Account\s+[^\n]*?(\d{{4}})\s+Statement Date\s+{DATE}[\s\S]*?Statement Balance\s+(-?){USD}(-?)', t)
        if not x or not float(x[4].replace(',', '')): return []
        return [entry('balance', x[4], 'USD', on(x[2], sent), '', x[1], 'statement balance, ' + ('in your favor' if x[3] or x[5] else 'owed'))]
    return []


@parser('etherfi', 'ether.fi', r'(?i)^re:|authentication code|confirmation code|sign.?in|declined|frozen|deleted|spending limit|maintenance|terms|activate|shipped|order is processing'
        r'|verified|requires your review|upgrade|joining|cashback|earn|confirm your device|spending power')
def etherfi(h, t):
    sub, sent = h['subject'], h['date']
    if sub in ('Deposit received in your ether.fi vault', 'You made a deposit to your ether.fi vault'):
        m = re.search(r'(?i)\bdeposit of ([\d,]+(?:\.\d+)?) ([A-Z][A-Za-z0-9]{1,9}) has arrived in your ether\.fi vault', t)
        return [entry('transfer_in', m[1], m[2], sent, '', 'vault', 'deposit')] if m else []
    if sub == 'Your trade has been completed':
        m = re.search(r'You exchanged\s+([\d,]+(?:\.\d+)?) (\w+)\s+You received\s+([\d,]+(?:\.\d+)?) (\w+)', t)
        return [entry('trade', m[1], m[2], sent, '', 'vault', f'received {m[3]} {m[4]}')] if m else []
    if sub == 'Alert: Spendable Balance is Low':
        m = re.search(rf'spendable amount is lower than usual\W+{USD} left', t)
        return [entry('balance', m[1], 'USD', sent, '', 'vault', 'spendable')] if m and float(m[1].replace(',', '')) else []
    if sub.startswith('A delayed transaction has been completed'):
        m = re.search(rf'Your {USD} transaction at (.+?) on {DATE} was delayed during processing\. It has now been completed', t)
        return [entry('spend', m[1], 'USD', on(m[3], sent), m[2], 'card', 'delayed transaction')] if m else []
    if sub == 'Your vault balance has been adjusted':
        m = re.search(rf'vault balance has just (decreased|increased) by {USD} due to .*? transaction at (.+?)\. If you', t)
        return [entry('spend' if m[1] == 'decreased' else 'refund', m[2], 'USD', sent, m[3], 'card', 'adjustment')] if m else []
    if sub.endswith('Correction to your account balance'):
        m = re.search(rf'we have corrected this, and {USD} has been added to Vault balance', t)
        return [entry('refund', m[1], 'USD', sent, '', 'vault', 'correction')] if m else []
    return []


@parser('venmo', 'venmo.com', r'(?i)transaction history|added and verified|wants to be friends|venmo friend|remembered device|verify|get verified|card has been added|scams'
        r'|upcoming changes|look for the venmo button|declined transaction')
def venmo(h, t):
    sub, sent = h['subject'], h['date']
    if m := (re.fullmatch(rf'(You) paid (.+) {USD}', sub) or re.fullmatch(rf'(.+) paid you {USD}', sub) or re.match(rf'(.+) paid {USD} to your Venmo account', sub)):
        out = m[1] == 'You'
        who, amount = (m[2], m[3]) if out else (m[1], m[2])
        x = re.search(rf'Transaction details\s+Date\s+{DATE}(?:\s+Status\s+(\w+))?\s+Transaction ID', t)
        # The body repeats the payment, and a payment made says whether it went through.
        if not x or (x[2] or 'Completed') != 'Completed' or (out and not x[2]) or (f'You paid {who}' if out else f'{who} paid you').lower() not in t.lower(): return []
        note = find(r'\$\s*[\d,]+\s*\.\s*\d\d\n([\s\S]{0,300}?)\n?See transaction', t)
        return [entry('spend' if out else 'income', amount, 'USD', on(x[1], sent), who, '', ' '.join(note.split()))]
    if m := re.fullmatch(rf'Receipt from (.+?) ?- {USD}', sub):
        return [entry('spend', m[2], 'USD', sent, m[1], 'card', 'purchase')] if re.search(rf'Total:\s*{re.escape("$" + m[2])}', t) else []
    x = re.search(rf'(?i)Initiated on\s+([^\n]+)\s+Transfer amount\s+{USD}[\s\S]*?Destination\s+([^\n]+)', t)
    if x and sub == 'Your Venmo Standard transfer has been initiated' and 'Standard transfer initiated' in t:
        return [entry('transfer_out', x[2], 'USD', on(find(DATE, x[1]), sent), x[3], '', 'to bank')]
    if x and sub == 'You canceled your standard transfer' and 'Standard transfer canceled' in t:
        return [entry('transfer_in', x[2], 'USD', sent, x[3], '', 'canceled transfer to bank')]
    return []


@parser('binance', 'binance.com', r'提现申请确认|白名单|登录|资金费用|转账确认|止盈止损|安全|条款|公告|客服|账户滥用|资金回填|验证|新增收款方式')
def binance(h, t):
    """Deposits and withdrawals only."""
    m = re.match(r'【币安】([A-Z0-9]{1,15}) ?(充值|提现)成功提醒 ?- ?(\d{4}-\d\d-\d\d \d\d:\d\d:\d\d) ?\(UTC\)', h['subject'])
    if not m: return []
    # The asset comes from the subject: in the body it follows the amount without a space, and it may hold digits.
    coin, at = m[1], dt.datetime.fromisoformat(m[3] + '+00:00').astimezone()
    if m[2] == '充值':
        x = re.search(rf'(?m)^([\d,]+(?:\.\d+)?) ?{coin}的充值现已到账', t)
        return [entry('transfer_in', x[1], coin, at, '', '', 'deposit')] if x else []
    x = re.search(rf'您已成功从账户中提取 ?([\d,]+(?:\.\d+)?) ?{coin}。', t)
    to = find(r'提现地址 ?[:：] ?(\w+)', t)
    return [entry('transfer_out', x[1], coin, at, f'address ending {to[-4:]}' if to else '', '', 'withdrawal')] if x else []


def text_of(msg):
    """The words of a mail, one line per block. The plain part is used when it holds more than a stub."""
    got = {}
    for p in msg.walk():
        if p.get_content_maintype() != 'text' or p.get_filename(): continue
        data = p.get_payload(decode=True) or b''
        try: t = data.decode(p.get_content_charset() or 'utf-8', 'replace')
        except LookupError: t = data.decode('utf-8', 'replace')
        if p.get_content_subtype() == 'html':
            t = re.sub(r'(?is)<(style|script|head)\b.*?</\1>|<!--.*?-->', ' ', t)
            t = html.unescape(re.sub(r'<[^>]+>', ' ', re.sub(r'(?i)<br\s*/?>|</(p|div|tr|td|h\d)>', '\n', t)))
        t = re.sub(r'[\u200b-\u200f\ufeff]', '', t.replace('\r', ''))
        got.setdefault(p.get_content_subtype(), re.sub(r'\s*\n\s*', '\n', re.sub(r'[^\S\n]+', ' ', t)).strip())
    plain = got.get('plain', '')
    return plain if len(plain) > 80 else got.get('html', plain)


def ref_of(user, msg):
    key = (msg.get('Message-ID') or '').strip() or f"{msg.get('Date')}|{msg.get('Subject')}"
    return hashlib.sha256(f'{user.lower()}\n{key}'.encode('utf-8', 'replace')).hexdigest()[:20]


def book(user, raw):
    """(institution, state, subject, entries) of one raw mail. state: booked, ignored or unknown. None for another sender."""
    msg = email.message_from_bytes(raw)
    sender = email.utils.parseaddr(header(msg, 'From'))[1]
    for name, pattern, _, ignore, parse in PARSERS:
        if not pattern.search(sender): continue
        subject = header(msg, 'Subject').strip()
        if ignore.search(subject): return name, 'ignored', subject, []
        try:
            when = email.utils.parsedate_to_datetime(msg['Date']).astimezone()
            got = parse({'subject': subject, 'date': when.replace(tzinfo=None)}, text_of(msg))
        except (ValueError, TypeError): got = []      # an odd date or amount is a refusal, not a crash
        ref = ref_of(user, msg)
        return name, 'booked' if got else 'unknown', subject, [
            {'id': f'{ref}-{n}', 'institution': name, 'source': f'mail:{name}', 'ref': ref, **e} for n, e in enumerate(got)]
    return None


def fetch(user, password, since, known=()):
    """Raw mail of every known sender since a unix time, read only. A mail that is already booked, or whose subject
    is ignored, comes back with its headers only: that is enough to count it."""
    m = imaplib.IMAP4_SSL('imap.gmail.com', 993, timeout=40)
    try:
        try: m.login(user, password)
        except imaplib.IMAP4.error: raise RuntimeError(f'{user} 登不进去，检查应用专用密码') from None
        everything = next(x for x in m.list()[1] if b'\\All' in x).decode()
        ok, _ = m.select(re.search(r'"/" (.+)$', everything).group(1), readonly=True)
        if ok != 'OK': raise RuntimeError(f'{user} 打不开“所有邮件”')
        for name, pattern, domain, ignore, _ in PARSERS:
            ids = m.uid('SEARCH', 'X-GM-RAW', f'"from:{domain} after:{int(since)}"')[1][0].split()
            for uid in ids:
                head = next((x[1] for x in m.uid('FETCH', uid, SINCE_FIELDS)[1] if isinstance(x, tuple)), None)
                if head is None: continue
                msg = email.message_from_bytes(head)
                if ref_of(user, msg) in known or ignore.search(header(msg, 'Subject').strip()): yield head; continue
                raw = next((x[1] for x in m.uid('FETCH', uid, '(BODY.PEEK[])')[1] if isinstance(x, tuple)), None)
                if raw is not None: yield raw
    finally:
        try: m.logout()
        except (OSError, imaplib.IMAP4.error): pass
