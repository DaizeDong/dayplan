"""Texts and calls of one Android phone over USB, read only. Contacts in full; strangers' calls are only counted
unless they matter.

config: adb (path of adb), serial (USB serial number).
"""
import collections, datetime as dt, pathlib, re, subprocess

TITLE = '手机'
NEEDS = 'adb, the phone plugged in with USB debugging allowed, or its Wi-Fi address in `wifi`'
CODE_SMS = re.compile(r'(?i)verification|one.?time|passcode|security code|验证码|校验码|动态码|\bOTP\b|\bcode (is|:)|\b(this|enter|payment) code\b|\bcode:? \d{4,8}\b')


def rows_of(text, fields):
    """`content query` prints `Row: 0 a=1, b=2, body=...`; the last field may hold commas and line breaks."""
    pat = re.compile(', '.join(f'{f}=(.*?)' for f in fields) + r'\Z', re.S)
    for part in re.split(r'(?m)^Row: \d+ ', text)[1:]:
        m = pat.match(part.rstrip('\r\n'))
        if m: yield ['' if x == 'NULL' else x for x in m.groups()]


def long_texts(ask, since):
    """MMS since a unix time, as (id, number, milliseconds, box, text). Long texts, group texts and many notices of firms come
    this way and are not in the SMS table. The time is in seconds here, and 137 marks the sender."""
    rows = ask('content://mms', ('_id', 'date', 'msg_box'), f'date>{int(since)}')
    if not rows: return
    words = collections.defaultdict(list)
    for mid, text in ask('content://mms/part', ('mid', 'text'), f"mid>={min(int(r[0]) for r in rows)} AND ct='text/plain'"): words[mid].append(text)
    for mid, at, box in rows:
        sender = ask(f'content://mms/{mid}/addr', ('address', 'type'), 'type=137')
        yield mid, sender[0][0] if sender and box != '2' else '', str(int(at) * 1000), box, ' '.join(words[mid]) or '（只有图片）'


def collect(since, cfg, ctx):
    adb = pathlib.Path(cfg['adb']).expanduser() if cfg.get('adb') else None
    if not adb or not adb.exists(): raise RuntimeError('config.json 里手机的 adb 没写，或者那个位置不存在')
    serial, mask = ctx.phone(adb, cfg), ctx.mask

    def ask(uri, fields, where=''):
        cmd = f'content query --uri {uri} --projection {":".join(fields)}' + (f' --where "{where}"' if where else '')
        r = subprocess.run([str(adb), '-s', serial, 'shell', cmd], capture_output=True, text=True, encoding='utf-8', errors='replace', timeout=60)
        if r.returncode or 'Exception' in (r.stdout + r.stderr)[:400]: raise RuntimeError((r.stderr or r.stdout).strip()[:160] or '手机没有回应')
        return list(rows_of(r.stdout, fields))
    state = subprocess.run([str(adb), '-s', serial, 'get-state'], capture_output=True, text=True, timeout=20)
    if state.stdout.strip() != 'device': raise RuntimeError('手机没连上，或者没点允许 USB 调试')
    tail = lambda n: re.sub(r'\D', '', n)[-10:]
    names = {tail(n): w for w, n in ask('content://com.android.contacts/data/phones', ('display_name', 'data1')) if len(tail(n)) >= 7}
    who, at = lambda n: names.get(tail(n)), lambda ms: f'{dt.datetime.fromtimestamp(int(ms) / 1000):%m-%d %H:%M}'
    cut, known, other, codes = int(since * 1000), [], collections.OrderedDict(), 0
    texts = ask('content://sms', ('address', 'date', 'type', 'body'), f'date>{cut}') + [r[1:] for r in long_texts(ask, since)]
    texts.sort(key=lambda r: int(r[1]))
    for num, date, kind, body in texts:
        if CODE_SMS.search(body): codes += 1; continue
        t = f"{at(date)} {'我' if kind == '2' else '对方'}：{mask(body)}"
        if who(num): known.append(f'{who(num)} {t}')
        else: other.setdefault(num, []).append(t)
    out = ['短信，联系人：'] + (known or ['没有']) + ['短信，其他号码（每个号码只列最近 3 条）：']
    out += [f'{n}（{len(v)} 条）' + ' / '.join(v[-3:]) for n, v in other.items()] or ['没有']
    if codes: out.append(f'另有 {codes} 条验证码，没列')
    word = {'1': '接了', '2': '打出', '3': '没接到', '4': '语音留言', '5': '拒接', '6': '拦截', '7': '在别处接了'}
    calls, strange = [], collections.OrderedDict()
    log = sorted(ask('content://call_log/calls', ('number', 'date', 'duration', 'type', 'transcription'), f'date>{cut}'), key=lambda r: int(r[1]))
    if not texts and not log: return ''
    for num, date, secs, kind, note in log:
        t = f"{at(date)} {word.get(kind, kind)}" + (f' {int(secs) // 60} 分 {int(secs) % 60} 秒' if secs not in ('', '0') else '') + (f'，留言：{mask(note)}' if note else '')
        if who(num): calls.append(f'{who(num)} {t}')
        else: strange.setdefault(num, []).append((kind, int(secs or 0), bool(note), t))
    out += ['通话，联系人：'] + (calls or ['没有'])
    # A stranger matters if he called them, talked for over a minute, or they left a message.
    real = {n: v for n, v in strange.items() if any(k == '2' or (k == '1' and sec >= 60) or note or k == '4' for k, sec, note, _ in v)}
    out += ['通话，不在联系人里但可能有用（你打过、聊过一分钟以上、或有留言）：'] + ([f"{n}：" + ' / '.join(x[3] for x in v[-4:]) for n, v in real.items()] or ['没有'])
    out.append(f'其余陌生来电 {sum(len(v) for n, v in strange.items() if n not in real)} 个，多半是骚扰，没列')
    return '\n'.join(out)
