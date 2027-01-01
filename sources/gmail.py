"""One Gmail box over IMAP: new mail and what the person sent. Read-only, nothing is marked as read.

Mail from a person, and sent mail, carry the start of their text; bulk mail is one subject line.
config: user, password (secret ref, an app password), noise (regex on subject or sender: left out).
"""
import collections, contextlib, email, email.utils, html, imaplib, re
from email.header import decode_header, make_header

TITLE, WATCH_EVERY = 'Gmail', 300
NEEDS = 'address, app password'
NOISE = r'(?i)verification code|验证码|newsletter|unsubscribe'
ROBOT = re.compile(r'(?i)no.?reply|do.?not.?reply|notification|system@|mailer-daemon')
# Where the message's own words end: a quoted reply or a signature starts here.
QUOTED = re.compile(r'(?m)^[ \t]*(?:On\b[^\n]{0,200}(?:\n[^\n]{0,200}){0,2}?\bwrote:[ \t]*$|在[^\n]{0,200}写道[:：]|-{2,} ?(?:Original Message|原始邮件)'
                    r'|_{10,}|(?:From|发件人)[:：][^\n]*\n(?:Sent|Date|发送时间|日期)[:：]|-- ?$|>)')
# The header lines of a mail passed on inside another one.
PASSED_ON = re.compile(r'(?m)^[ \t]*(?:From|发件人)[:：][^\n]*\n(?:(?:[^\n]*\S[^\n]*\n){0,3}?[ \t]*(?:Sent|Date|To|Cc|Subject|发送时间|日期|收件人|抄送|主题)[:：][^\n]*\n?)+')
FORWARD = re.compile(r'(?i)\s*(?:fwd?|转发)[:：]')
BODIES, SNIPPET = 40, 300


def header(h, name):
    return re.sub(r'\s+', ' ', str(make_header(decode_header(h.get(name, '') or ''))))


def fetch_headers(m, ids):
    """(uid, flags and labels, headers) for each mail."""
    for a in range(0, len(ids), 100):
        got = m.uid('FETCH', b','.join(ids[a:a + 100]), '(X-GM-LABELS BODY.PEEK[HEADER.FIELDS '
                    '(DATE FROM TO SUBJECT LIST-UNSUBSCRIBE PRECEDENCE CONTENT-TYPE CONTENT-TRANSFER-ENCODING)])')[1]
        for i, x in enumerate(got):
            if not isinstance(x, tuple): continue
            tail = got[i + 1] if i + 1 < len(got) and isinstance(got[i + 1], bytes) else b''      # UID may follow the headers
            uid = re.search(rb'\bUID (\d+)', x[0]) or re.search(rb'\bUID (\d+)', tail)
            yield uid and uid.group(1), x[0], email.message_from_bytes(x[1])


def unquoted(t, forward):
    """t up to the first quoted reply or signature. What a forward passes on is its content, so it stays."""
    cut = QUOTED.search(t)
    if not cut: return t
    kept, head = t[:cut.start()], forward and PASSED_ON.search(t, cut.start())
    if head: return kept + head[0].split('\n')[0] + '\n' + unquoted(t[head.end():], forward)
    return kept if kept.strip() or not forward else unquoted(t[cut.end():], forward)


def own_text(h, raw):
    """The message's own words from the start of its body, and the mail it forwards."""
    head = ''.join(f'{k}: {h[k]}\n' for k in ('Content-Type', 'Content-Transfer-Encoding') if h[k])
    msg = email.message_from_bytes(head.encode('utf-8', 'replace') + b'\n' + raw)
    parts = [p for p in msg.walk() if not p.is_multipart() and p.get_content_maintype() == 'text']
    part = next((p for p in parts if p.get_content_subtype() == 'plain'), parts[0] if parts else None)
    if part is None: return ''
    if str(part.get('Content-Transfer-Encoding', '')).strip().lower() == 'base64':      # cut off mid-group by the 4 KB limit
        data = re.sub(r'\s', '', part.get_payload())
        part.set_payload(data[:len(data) // 4 * 4])
    data = part.get_payload(decode=True) or b''
    try: t = data.decode(part.get_content_charset() or 'utf-8', 'replace')
    except LookupError: t = data.decode('utf-8', 'replace')
    if part.get_content_subtype() == 'html':
        t = re.sub(r'(?is)<(style|script|head)\b.*?(</\1>|\Z)|<blockquote.*|<[^>]*\Z', ' ', t)
        t = html.unescape(re.sub(r'<[^>]+>', ' ', re.sub(r'(?i)<br\s*/?>|</(p|div|tr)>', '\n', t)))
    t = t.replace('\r', '')
    forward = bool(FORWARD.match(header(h, 'Subject')) or re.search('(?i)forwarded message', t))
    return unquoted(re.sub(r'(?m)^[ \t]*>+ ?', '', t) if forward else t, forward).strip()


@contextlib.contextmanager
def opened(cfg, ctx):
    """The box with all mail, opened for reading."""
    m = imaplib.IMAP4_SSL('imap.gmail.com', 993, timeout=25)
    try:
        m.login(cfg['user'], ctx.secret(cfg['password']))
    except imaplib.IMAP4.error:
        raise RuntimeError(f"{cfg['user']} 登不进去，检查应用专用密码") from None
    try:
        everything = next(x for x in m.list()[1] if b'\\All' in x).decode()
        m.select(re.search(r'"/" (.+)$', everything).group(1), readonly=True)
        yield m
    finally:
        m.logout()


def newer(since, cfg, ctx, who):
    """Mail from one sender: an address, a domain or a name."""
    who = re.sub(r'[^\w@.\- ]', '', who)
    with opened(cfg, ctx) as m:
        ids = m.uid('SEARCH', 'X-GM-RAW', f'"after:{int(since)} -from:me from:({who})"')[1][0].split()[-20:]
        out = []
        for uid, _, h in fetch_headers(m, ids):
            got = m.uid('FETCH', uid, '(BODY.PEEK[TEXT]<0.4096>)')[1]
            text = own_text(h, next((x[1] for x in got if isinstance(x, tuple)), b''))
            at = email.utils.parsedate_to_datetime(h['Date']).timestamp()
            out.append(('dm', header(h, 'Subject')[:120], at, False, header(h, 'From')[:60], text))
        return out


def collect(since, cfg, ctx):
    noise = re.compile(cfg.get('noise') or NOISE)
    with opened(cfg, ctx) as m:
        search = lambda q: m.uid('SEARCH', 'X-GM-RAW', f'"after:{int(since)} {q}"')[1][0].split()
        seen, left = collections.OrderedDict(), BODIES

        def snippet(uid, h):
            nonlocal left
            if not uid or left <= 0: return ''
            left -= 1
            got = m.uid('FETCH', uid, '(BODY.PEEK[TEXT]<0.4096>)')[1]
            raw = next((x[1] for x in got if isinstance(x, tuple)), b'')
            t = ctx.mask(own_text(h, raw), SNIPPET)
            return f'\n    {t}' if t else ''

        # Sent mail first: it says what is already answered, so it gets its share of the body limit.
        sent = []
        for uid, _, h in reversed(list(fetch_headers(m, search('from:me -in:drafts -in:chats')[-100:]))):
            to = re.sub(r'<.*?>', '', header(h, 'To')).strip(' "')[:60] or header(h, 'To')[:60]
            sent.append(f"我发出 → {to} | {header(h, 'Subject')[:120]}（{header(h, 'Date')[5:11]}）" + snippet(uid, h))

        for uid, meta, h in fetch_headers(m, search('-from:me')[-400:]):
            sender, sub = header(h, 'From'), header(h, 'Subject')[:120]
            who = re.sub(r'<.*?>', '', sender).strip(' "')[:30]
            if noise.search(sub) or noise.search(who): continue
            e = seen.setdefault((who, re.sub(r'\d+|^(re|fwd?):\s*', '', sub.lower())[:40]), [0, '', []])
            e[0] += 1; e[1] = f"{'* ' if b'Important' in meta else ''}{header(h, 'Date')[5:11]} {who} | {sub}"
            address = (re.findall(r'<(.*?)>', sender) or [sender])[-1]
            if not (h['List-Unsubscribe'] or header(h, 'Precedence').strip().lower() == 'bulk' or ROBOT.search(address)):
                e[2].append((uid, h))
        out = []
        for n, line, personal in reversed(list(seen.values())):      # newest first for the body limit
            texts = [snippet(uid, h) for uid, h in reversed(personal[-3:])]
            out.append((f'{line}（{n} 封）' if n > 1 else line) + ''.join(reversed(texts)))
    return '\n'.join(out[::-1] + sent[::-1])
