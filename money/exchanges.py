"""Read only access to crypto exchanges: one class per exchange, one list in <home>/money/pull.json.

Every exchange first answers `check()`. A key that may trade, withdraw or move funds is refused before anything
else is asked, and the run says to make a new key that can only read. Where an exchange cannot report the rights
of a key, `check()` asks for something a reading key may not do, with arguments that cannot succeed, and accepts
only the answer that the right is missing.

Each exchange gives `balances()` as (account, currency, amount) and `flows(since)` as ledger entries.
`send` is the only way out, so tests can put made up answers in its place.
"""
import base64, datetime as dt, hashlib, hmac, json, secrets, time, urllib.parse

from money import net

send = net.send
DAY = 86400


def _ms(): return int(time.time() * 1000)
def _num(x):
    try: return float(x or 0)
    except (TypeError, ValueError): return 0.0
def _at(ms): return dt.datetime.fromtimestamp(int(ms) / 1000).replace(microsecond=0).isoformat()


class Refused(Exception):
    """The key may do more than read. Nothing else is asked with it."""


class Exchange:
    host = ''; via = None; name = ''; fields = ('api_key', 'api_secret')

    def __init__(self, keys, via=None, name=None):
        self.key, self.secret = keys['api_key'], keys['api_secret']; self.passphrase = keys.get('passphrase', '')
        self.via = via or self.via; self.name = name or self.name

    def call(self, method, path, query=None, body=None, host=None):
        status, got = self.request(method, path, dict(query or {}), body, host or self.host)
        if status >= 400 or got is None: raise RuntimeError(f'{self.name} {path} 回了 {status}：{str(got)[:160]}')
        return got

    def entry(self, kind, amount, currency, at, ref, account='', memo=''):
        r = f'{self.name}-{ref}'
        return {'id': r, 'at': at, 'institution': self.name, 'account': account, 'kind': kind, 'amount': abs(_num(amount)), 'currency': currency,
                'counterparty': '', 'memo': memo[:200], 'source': f'api:{self.name}', 'ref': r}


def refuse_if(rights, what):
    if rights: raise Refused(f'{what} 这把密钥还能{"、".join(rights)}，没有用它读任何东西。请删掉它，重建一把只勾「读取」的')


def _hmac(secret, msg, algo=hashlib.sha256): return hmac.new(secret.encode() if isinstance(secret, str) else secret, msg.encode(), algo)


# ---- Binance ----
class Binance(Exchange):
    host, via, name = 'api.binance.com', None, 'binance'
    READ = {'enableReading', 'enableFixReadOnly', 'ipRestrict'}

    def request(self, method, path, query, body, host):
        query.update(timestamp=_ms(), recvWindow=10000); q = urllib.parse.urlencode(query)
        q += '&signature=' + _hmac(self.secret, q).hexdigest()
        return send(method, host, f'{path}?{q}', {'X-MBX-APIKEY': self.key})

    def check(self):
        r = self.call('GET', '/sapi/v1/account/apiRestrictions')
        if not r.get('enableReading'): raise Refused('binance 这把密钥连读取都没开')
        refuse_if([k for k, v in r.items() if v is True and k not in self.READ], 'binance')

    def balances(self):
        for a in self.call('POST', '/sapi/v3/asset/getUserAsset'): yield 'spot', a['asset'], sum(_num(a.get(k)) for k in ('free', 'locked', 'freeze', 'withdrawing'))
        for a in self.call('POST', '/sapi/v1/asset/get-funding-asset'): yield 'funding', a['asset'], sum(_num(a.get(k)) for k in ('free', 'locked', 'freeze', 'withdrawing'))
        for kind, field in (('flexible', 'totalAmount'), ('locked', 'amount')):
            for a in self.call('GET', f'/sapi/v1/simple-earn/{kind}/position', {'size': 100}).get('rows', []): yield f'earn {kind}', a['asset'], _num(a.get(field))

    def flows(self, since):
        start = max(since, time.time() - 89 * DAY)
        for d in self.call('GET', '/sapi/v1/capital/deposit/hisrec', {'startTime': int(start * 1000)}):
            if d.get('status') == 1: yield self.entry('transfer_in', d['amount'], d['coin'], _at(d['insertTime']), f"dep-{d.get('id') or d['txId']}", memo='deposit')
        for w in self.call('GET', '/sapi/v1/capital/withdraw/history', {'startTime': int(start * 1000)}):
            if w.get('status') == 6: yield self.entry('transfer_out', w['amount'], w['coin'], w['applyTime'].replace(' ', 'T'), f"wd-{w['id']}", memo='withdrawal')


# ---- OKX ----
class OKX(Exchange):
    host, name, fields = 'www.okx.com', 'okx', ('api_key', 'api_secret', 'passphrase')

    def request(self, method, path, query, body, host):
        p = path + ('?' + urllib.parse.urlencode(query) if query else ''); b = json.dumps(body) if body else ''
        ts = dt.datetime.now(dt.timezone.utc).strftime('%Y-%m-%dT%H:%M:%S.') + f'{dt.datetime.now().microsecond // 1000:03d}Z'
        sign = base64.b64encode(_hmac(self.secret, ts + method + p + b).digest()).decode()
        return send(method, host, p, {'OK-ACCESS-KEY': self.key, 'OK-ACCESS-SIGN': sign, 'OK-ACCESS-TIMESTAMP': ts, 'OK-ACCESS-PASSPHRASE': self.passphrase,
                                      'Content-Type': 'application/json'}, b or None)

    def data(self, path, query=None):
        r = self.call('GET', path, query)
        if str(r.get('code')) != '0': raise RuntimeError(f"okx {path}：{r.get('msg')}")
        return r['data']

    def check(self):
        perm = set(self.data('/api/v5/account/config')[0].get('perm', '').split(','))
        refuse_if(sorted(perm - {'read_only'}), 'okx')

    def balances(self):
        for d in (self.data('/api/v5/account/balance') or [{}])[0].get('details', []): yield 'trading', d['ccy'], _num(d.get('eq'))
        for d in self.data('/api/v5/asset/balances'): yield 'funding', d['ccy'], _num(d.get('bal'))
        for d in self.data('/api/v5/finance/savings/balance'): yield 'earn', d['ccy'], _num(d.get('amt'))

    def flows(self, since):
        for d in self.data('/api/v5/asset/deposit-history', {'after': _ms(), 'before': int(since * 1000)}):
            if d.get('state') == '2': yield self.entry('transfer_in', d['amt'], d['ccy'], _at(d['ts']), f"dep-{d['depId']}", memo='deposit')
        for w in self.data('/api/v5/asset/withdrawal-history', {'after': _ms(), 'before': int(since * 1000)}):
            if w.get('state') == '2': yield self.entry('transfer_out', w['amt'], w['ccy'], _at(w['ts']), f"wd-{w['wdId']}", memo='withdrawal')


# ---- Bitget ----
class Bitget(Exchange):
    host, name, fields = 'api.bitget.com', 'bitget', ('api_key', 'api_secret', 'passphrase')

    def request(self, method, path, query, body, host):
        q = urllib.parse.urlencode(query); b = json.dumps(body) if body else ''; ts = str(_ms())
        sign = base64.b64encode(_hmac(self.secret, ts + method + path + ('?' + q if q else '') + b).digest()).decode()
        return send(method, host, path + ('?' + q if q else ''), {'ACCESS-KEY': self.key, 'ACCESS-SIGN': sign, 'ACCESS-TIMESTAMP': ts,
                    'ACCESS-PASSPHRASE': self.passphrase, 'Content-Type': 'application/json', 'locale': 'en-US'}, b or None)

    def data(self, path, query=None):
        r = self.call('GET', path, query)
        if r.get('code') != '00000': raise RuntimeError(f"bitget {path}：{r.get('msg')}")
        return r['data']

    def check(self):
        rights = self.data('/api/v2/spot/account/info').get('authorities') or []
        if not rights: raise Refused('bitget 没说这把密钥有哪些权限，没有用它')
        refuse_if([a for a in rights if not str(a).endswith('r')], 'bitget')      # read rights end in r, write rights in w

    def balances(self):
        for a in self.data('/api/v2/spot/account/assets'): yield 'spot', a['coin'].upper(), sum(_num(a.get(k)) for k in ('available', 'frozen', 'locked'))
        for a in self.data('/api/v2/earn/account/assets'): yield 'earn', a['coin'].upper(), _num(a.get('amount'))
        for a in self.data('/api/v2/mix/account/accounts', {'productType': 'USDT-FUTURES'}): yield 'futures', a['marginCoin'].upper(), _num(a.get('accountEquity'))

    def flows(self, since):
        start = max(since, time.time() - 89 * DAY); q = {'startTime': int(start * 1000), 'endTime': _ms(), 'limit': 100}
        for d in self.data('/api/v2/spot/wallet/deposit-records', q):
            if d.get('status') == 'success': yield self.entry('transfer_in', d['size'], d['coin'].upper(), _at(d['cTime']), f"dep-{d['orderId']}", memo='deposit')
        for w in self.data('/api/v2/spot/wallet/withdrawal-records', q):
            if w.get('status') == 'success': yield self.entry('transfer_out', w['size'], w['coin'].upper(), _at(w['cTime']), f"wd-{w['orderId']}", memo='withdrawal')


# ---- Bybit ----
class Bybit(Exchange):
    host, name = 'api.bybit.com', 'bybit'

    def request(self, method, path, query, body, host):
        q = urllib.parse.urlencode(query); ts = str(_ms()); recv = '10000'
        sign = _hmac(self.secret, ts + self.key + recv + q).hexdigest()
        return send(method, host, path + ('?' + q if q else ''), {'X-BAPI-API-KEY': self.key, 'X-BAPI-TIMESTAMP': ts, 'X-BAPI-RECV-WINDOW': recv, 'X-BAPI-SIGN': sign})

    def data(self, path, query=None):
        r = self.call('GET', path, query)
        if r.get('retCode') != 0: raise RuntimeError(f"bybit {path}：{r.get('retMsg')}")
        return r['result']

    def check(self):
        r = self.data('/v5/user/query-api')
        if str(r.get('readOnly')) != '1': refuse_if(['交易或划转'], 'bybit')
        refuse_if([p for p in (r.get('permissions') or {}).get('Wallet', []) if p.lower() == 'withdraw'], 'bybit')

    def balances(self):
        for a in (self.data('/v5/account/wallet-balance', {'accountType': 'UNIFIED'}).get('list') or [{}])[0].get('coin', []): yield 'unified', a['coin'], _num(a.get('walletBalance'))
        for a in self.data('/v5/asset/transfer/query-account-coins-balance', {'accountType': 'FUND'}).get('balance', []): yield 'funding', a['coin'], _num(a.get('walletBalance'))

    def flows(self, since):
        start = max(since, time.time() - 89 * DAY)
        while start < time.time():      # thirty days at most per question
            q = {'startTime': int(start * 1000), 'endTime': int(min(start + 29 * DAY, time.time()) * 1000), 'limit': 50}
            for d in self.data('/v5/asset/deposit/query-record', q).get('rows', []):
                if str(d.get('status')) == '3': yield self.entry('transfer_in', d['amount'], d['coin'], _at(d['successAt']), f"dep-{d.get('id') or d['txID']}", memo='deposit')
            for w in self.data('/v5/asset/withdraw/query-record', q).get('rows', []):
                if w.get('status') == 'success': yield self.entry('transfer_out', w['amount'], w['coin'], _at(w['createTime']), f"wd-{w['withdrawId']}", memo='withdrawal')
            start += 29 * DAY


# ---- Kraken ----
class Kraken(Exchange):
    host, name = 'api.kraken.com', 'kraken'

    def request(self, method, path, query, body, host):
        query['nonce'] = str(time.time_ns() // 1000); post = urllib.parse.urlencode(query)
        digest = path.encode() + hashlib.sha256((query['nonce'] + post).encode()).digest()
        sign = base64.b64encode(hmac.new(base64.b64decode(self.secret), digest, hashlib.sha512).digest()).decode()
        return send('POST', host, path, {'API-Key': self.key, 'API-Sign': sign, 'Content-Type': 'application/x-www-form-urlencoded'}, post)

    def private(self, name, **args):
        return self.call('POST', f'/0/private/{name}', args)

    def check(self):
        """Kraken cannot list the rights of a key. Ask for two things only a wider key may do, with arguments that cannot
        succeed: an order that is only checked, on a pair that does not exist, and the fee of a withdrawal to a saved
        address that does not exist. Anything but 'permission denied' means the right is there."""
        rights = []
        for what, name, args in (('交易', 'AddOrder', dict(pair='DAYPLANNONE', type='buy', ordertype='limit', price='1', volume='0', validate='true')),
                                 ('提现', 'WithdrawInfo', dict(asset='XXBT', key='dayplan-none', amount='0'))):
            if 'EGeneral:Permission denied' not in self.private(name, **args).get('error', []): rights.append(what)
        refuse_if(rights, 'kraken')

    def balances(self):
        r = self.private('Balance')
        if r.get('error'): raise RuntimeError(f"kraken Balance：{r['error']}")
        for asset, amount in r['result'].items(): yield 'spot', asset, _num(amount)

    def flows(self, since):
        for kind, name in (('deposit', 'transfer_in'), ('withdrawal', 'transfer_out')):
            r = self.private('Ledgers', type=kind, start=str(int(since)))
            if r.get('error'): raise RuntimeError(f"kraken Ledgers：{r['error']}")
            for lid, l in r['result'].get('ledger', {}).items():
                yield self.entry(name, l['amount'], l['asset'], _at(float(l['time']) * 1000), f'{kind}-{lid}', memo=kind)


# ---- Gate ----
class Gate(Exchange):
    host, name = 'api.gateio.ws', 'gate'

    def request(self, method, path, query, body, host):
        q = urllib.parse.urlencode(query); b = json.dumps(body) if body else ''; ts = str(int(time.time()))
        msg = '\n'.join((method, '/api/v4' + path, q, hashlib.sha512(b.encode()).hexdigest(), ts))
        sign = _hmac(self.secret, msg, hashlib.sha512).hexdigest()
        return send(method, host, '/api/v4' + path + ('?' + q if q else ''), {'KEY': self.key, 'Timestamp': ts, 'SIGN': sign, 'Content-Type': 'application/json'}, b or None)

    def check(self):
        """Gate cannot list the rights of a key either. An order for a pair that does not exist and a withdrawal of nothing
        in a currency that does not exist are both refused; only a refusal that names the key's rights counts."""
        rights = []
        for what, path, body in (('交易', '/spot/orders', {'currency_pair': 'DAYPLAN_NONE', 'side': 'buy', 'amount': '0', 'price': '1'}),
                                 ('提现', '/withdrawals', {'currency': 'DAYPLANNONE', 'amount': '0', 'address': 'none', 'chain': 'NONE'})):
            status, got = self.request('POST', path, {}, body, self.host)
            if not (status in (401, 403) and isinstance(got, dict) and got.get('label') in ('FORBIDDEN', 'READ_ONLY', 'KEY_NOT_ALLOWED', 'INVALID_KEY_PERMISSION')): rights.append(what)
        refuse_if(rights, 'gate')

    def balances(self):
        for a in self.call('GET', '/spot/accounts'): yield 'spot', a['currency'], _num(a.get('available')) + _num(a.get('locked'))
        for a in self.call('GET', '/earn/uni/lends'): yield 'earn', a['currency'], _num(a.get('amount'))

    def flows(self, since):
        start = max(since, time.time() - 89 * DAY)
        while start < time.time():
            q = {'from': int(start), 'to': int(min(start + 29 * DAY, time.time())), 'limit': 500}
            for d in self.call('GET', '/wallet/deposits', q):
                if d.get('status') == 'DONE': yield self.entry('transfer_in', d['amount'], d['currency'], _at(int(d['timestamp']) * 1000), f"dep-{d['id']}", memo='deposit')
            for w in self.call('GET', '/wallet/withdrawals', q):
                if w.get('status') == 'DONE': yield self.entry('transfer_out', w['amount'], w['currency'], _at(int(w['timestamp']) * 1000), f"wd-{w['id']}", memo='withdrawal')
            start += 29 * DAY


# ---- HTX ----
class HTX(Exchange):
    host, name = 'api.huobi.pro', 'htx'

    def request(self, method, path, query, body, host):
        query.update(AccessKeyId=self.key, SignatureMethod='HmacSHA256', SignatureVersion='2', Timestamp=dt.datetime.now(dt.timezone.utc).strftime('%Y-%m-%dT%H:%M:%S'))
        q = urllib.parse.urlencode(sorted(query.items()))
        q += '&Signature=' + urllib.parse.quote(base64.b64encode(_hmac(self.secret, f'{method}\n{host}\n{path}\n{q}').digest()).decode(), safe='')
        return send(method, host, f'{path}?{q}')

    def data(self, path, query=None):
        r = self.call('GET', path, query)
        if r.get('status') not in (None, 'ok') or r.get('code') not in (None, 200): raise RuntimeError(f'htx {path}：{str(r)[:160]}')
        return r['data']

    def check(self):
        uid = self.data('/v2/user/uid')
        keys = [k for k in self.data('/v2/user/api-key', {'uid': uid, 'accessKey': self.key}) if k.get('accessKey') == self.key]
        if not keys: raise Refused('htx 没说这把密钥有哪些权限，没有用它')
        refuse_if(sorted(set(keys[0].get('permission', '').split(',')) - {'readOnly'}), 'htx')

    def balances(self):
        for acct in self.data('/v1/account/accounts'):
            total = {}
            for b in self.data(f"/v1/account/accounts/{acct['id']}/balance").get('list', []): total[b['currency'].upper()] = total.get(b['currency'].upper(), 0) + _num(b.get('balance'))
            for c, v in total.items(): yield acct.get('type', 'spot'), c, v

    def flows(self, since):
        for kind, name, done in (('deposit', 'transfer_in', ('safe', 'confirmed')), ('withdraw', 'transfer_out', ('confirmed',))):
            for d in self.data('/v1/query/deposit-withdraw', {'type': kind, 'size': 500}):
                if d.get('state') in done and d['created-at'] >= since * 1000:
                    yield self.entry(name, d['amount'], d['currency'].upper(), _at(d['created-at']), f"{kind}-{d['id']}", memo=kind)


# ---- Coinbase (Advanced Trade, a key with an ECDSA private key) ----
P = 2 ** 256 - 2 ** 224 + 2 ** 192 + 2 ** 96 - 1
N = 0xFFFFFFFF00000000FFFFFFFFFFFFFFFFBCE6FAADA7179E84F3B9CAC2FC632551
G = (0x6B17D1F2E12C4247F8BCE6E563A440F277037D812DEB33A0F4A13945D898C296, 0x4FE342E2FE1A7F9B8EE7EB4A7C0F9E162BCE33576B315ECECBB6406837BF51F5)


def _add(a, b):
    if a is None: return b
    if b is None: return a
    if a[0] == b[0] and (a[1] + b[1]) % P == 0: return None
    lam = (3 * a[0] * a[0] - 3) * pow(2 * a[1], -1, P) if a == b else (b[1] - a[1]) * pow(b[0] - a[0], -1, P)
    x = (lam * lam - a[0] - b[0]) % P
    return x, (lam * (a[0] - x) - a[1]) % P


def _mul(k, pt=G):
    out = None
    while k:
        if k & 1: out = _add(out, pt)
        pt, k = _add(pt, pt), k >> 1
    return out


def es256(private, msg):
    """An ES256 signature (r || s) with the P-256 private number `private`."""
    z = int.from_bytes(hashlib.sha256(msg).digest(), 'big')
    while True:
        k = secrets.randbelow(N - 1) + 1; r = _mul(k)[0] % N
        s = pow(k, -1, N) * (z + r * private) % N
        if r and s: return r.to_bytes(32, 'big') + s.to_bytes(32, 'big')


def ec_private(pem):
    """The private number from a PEM 'EC PRIVATE KEY' (SEC 1), the form Coinbase hands out."""
    der = base64.b64decode(''.join(l for l in pem.replace('\\n', '\n').splitlines() if l and not l.startswith('-----')))
    at = der.find(b'\x02\x01\x01\x04\x20')
    if at < 0: raise Refused('coinbase 的私钥不是 ECDSA 格式。建密钥时签名算法选 ECDSA')
    return int.from_bytes(der[at + 5:at + 37], 'big')


def _b64url(b): return base64.urlsafe_b64encode(b).rstrip(b'=').decode()


class Coinbase(Exchange):
    host, name = 'api.coinbase.com', 'coinbase'

    def request(self, method, path, query, body, host):
        now = int(time.time())
        head = {'alg': 'ES256', 'kid': self.key, 'nonce': secrets.token_hex(16), 'typ': 'JWT'}
        claims = {'sub': self.key, 'iss': 'cdp', 'nbf': now, 'exp': now + 120, 'uri': f'{method} {host}{path}'}
        signing = _b64url(json.dumps(head).encode()) + '.' + _b64url(json.dumps(claims).encode())
        token = signing + '.' + _b64url(es256(ec_private(self.secret), signing.encode()))
        return send(method, host, path + ('?' + urllib.parse.urlencode(query) if query else ''), {'Authorization': f'Bearer {token}'})

    def check(self):
        r = self.call('GET', '/api/v3/brokerage/key_permissions')
        if not r.get('can_view'): raise Refused('coinbase 这把密钥连查看都没开')
        refuse_if([w for w, k in (('交易', 'can_trade'), ('转出', 'can_transfer')) if r.get(k)], 'coinbase')

    def balances(self):
        for a in self.call('GET', '/api/v3/brokerage/accounts', {'limit': 250}).get('accounts', []):
            yield a.get('type', 'wallet').lower().replace('account_type_', ''), a['currency'], _num(a['available_balance']['value']) + _num((a.get('hold') or {}).get('value'))

    def flows(self, since): return []      # not read yet: Coinbase keeps movements in another interface


# ---- Gemini ----
class Gemini(Exchange):
    host, name = 'api.gemini.com', 'gemini'

    def request(self, method, path, query, body, host):
        payload = base64.b64encode(json.dumps({'request': path, 'nonce': str(time.time_ns() // 1000), **query}).encode()).decode()
        return send('POST', host, path, {'X-GEMINI-APIKEY': self.key, 'X-GEMINI-PAYLOAD': payload, 'Content-Type': 'text/plain',
                                         'X-GEMINI-SIGNATURE': _hmac(self.secret, payload, hashlib.sha384).hexdigest(), 'Cache-Control': 'no-cache'})

    def check(self):
        r = self.call('POST', '/v1/roles')
        if not r.get('isAuditor'): refuse_if([w for w, k in (('交易', 'isTrader'), ('转出', 'isFundManager')) if r.get(k)] or ['做读取以外的事'], 'gemini')
        refuse_if([w for w, k in (('交易', 'isTrader'), ('转出', 'isFundManager')) if r.get(k)], 'gemini')

    def balances(self):
        for a in self.call('POST', '/v1/balances'): yield 'exchange', a['currency'], _num(a.get('amount'))

    def flows(self, since):
        for t in self.call('POST', '/v1/transfers', {'timestamp': int(since), 'limit_transfers': 50}):
            if t.get('status') in ('Complete', 'Advanced'):
                yield self.entry('transfer_in' if t['type'] == 'Deposit' else 'transfer_out', t['amount'], t['currency'], _at(t['timestampms']), f"{t['type']}-{t['eid']}", memo=t['type'].lower())


KINDS = {c.name: c for c in (Binance, OKX, Bitget, Bybit, Kraken, Gate, HTX, Coinbase, Gemini)}
