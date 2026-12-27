"""Banks and brokers through Plaid: a link page that only this computer can open, and a reader.

`money plaid-link` starts a page on 127.0.0.1 and opens it. You pick a bank in Plaid's own window and log in there.
The token Plaid hands back goes straight into credvault; <home>/money/plaid.json keeps only the bank's name, the
item id and the credvault reference. `money pull` then reads balances, new transactions and holdings.
"""
import datetime as dt, http.server, json, os, pathlib, secrets, subprocess, sys, threading, webbrowser

from money import net

send = net.send
HOSTS = {'sandbox': 'sandbox.plaid.com', 'production': 'production.plaid.com'}


class LoginNeeded(RuntimeError):
    """The bank wants the person to log in again in the link page."""


def post(env, keys, path, body):
    status, got = send('POST', HOSTS[env], path, {'Content-Type': 'application/json'}, json.dumps({'client_id': keys['client_id'], 'secret': keys['secret'], **body}))
    if status >= 400 or not isinstance(got, dict):
        code = got.get('error_code', '') if isinstance(got, dict) else ''
        if code in ('ITEM_LOGIN_REQUIRED', 'PENDING_EXPIRATION', 'ACCESS_NOT_GRANTED'): raise LoginNeeded(code)
        raise RuntimeError(f"plaid {path}：{code or status} {(got.get('error_message', '') if isinstance(got, dict) else str(got))[:120]}")
    return got


def items_path(home): return pathlib.Path(home) / 'money' / 'plaid.json'
def items(home):
    f = items_path(home)
    return json.loads(f.read_text(encoding='utf-8')) if f.exists() else []


def vault_put(lib, record, field, value):
    """Store one value in credvault. The value travels in the environment of a child process, never on a command line."""
    env = {**os.environ, 'PYTHONPATH': lib, 'PYTHONUTF8': '1'}
    run = lambda *a, **k: subprocess.run([sys.executable, '-X', 'utf8', '-m', 'credvault', *a], env={**env, **k}, capture_output=True, text=True, encoding='utf-8')
    if record not in run('list').stdout:
        r = run('new', '--platform', 'plaid', '--kind', 'app', '--status', 'active', '--id', record, '--display', 'Plaid 连接', '--tag', 'money')
        if r.returncode: raise RuntimeError('金库建记录失败：' + (r.stderr or r.stdout).strip()[:160])
    r = run('put', record, '--cred', field, '--kind', 'api_key', '--from-env', CREDVAULT_SECRET=value)
    if r.returncode: raise RuntimeError('令牌没存进金库：' + (r.stderr or r.stdout).strip()[:160])
    return f'cv://{record}/{field}'


def link(env, keys, home, store, name='dayplan'):
    """Exchange a public token for an access token and keep it. Returns a function the page calls."""
    def done(public_token, institution):
        got = post(env, keys, '/item/public_token/exchange', {'public_token': public_token})
        ref = store(f"item_{got['item_id'][-12:]}", got['access_token'])
        f = items_path(home); old = [i for i in items(home) if i['item_id'] != got['item_id']]
        f.write_text(json.dumps(old + [{'item_id': got['item_id'], 'institution': institution or '', 'token': ref, 'env': env,
                                        'linked': dt.date.today().isoformat()}], ensure_ascii=False, indent=1), encoding='utf-8')
        return institution
    return done


PAGE = """<!DOCTYPE html><html lang="zh"><head><meta charset="utf-8"><title>连一家银行</title>
<style>body{font:16px system-ui;margin:40px auto;max-width:560px;line-height:1.6}button{font:inherit;padding:10px 18px}#log{margin-top:20px}</style></head>
<body><h1>连一家银行</h1><p>点下面的按钮，在 Plaid 的窗口里选银行、登录。登录只发生在 Plaid 和银行之间，这个页面只收到一个令牌，直接存进金库。</p>
<p>只读：只取余额、流水和持仓。</p><button id="go">选一家银行</button><div id="log"></div>
<script src="https://cdn.plaid.com/link/v2/stable/link-initialize.js"></script>
<script>
const say = t => { const p = document.createElement('p'); p.textContent = t; document.getElementById('log').append(p); };
async function api(path, body) { const r = await fetch(location.pathname + path, {method: 'POST', body: JSON.stringify(body || {})}); return r.json(); }
document.getElementById('go').onclick = async () => {
  const t = await api('/token'); if (t.error) return say('没打开：' + t.error);
  Plaid.create({token: t.link_token,
    onSuccess: async (pt, meta) => { const r = await api('/done', {public_token: pt, institution: meta.institution && meta.institution.name});
      say(r.error ? '没存上：' + r.error : `连好了：${r.institution}。可以再连一家，或者关掉这一页。`); },
    onExit: (err) => say(err ? '中途退出：' + (err.display_message || err.error_code) : '已关掉 Plaid 窗口')}).open();
};
</script></body></html>"""


def serve(env, keys, home, store, products=('transactions',), optional=('investments', 'liabilities'), open_page=True):
    """The link page on 127.0.0.1 under a random path. Runs until it is stopped."""
    secret_path = '/' + secrets.token_urlsafe(16); done = link(env, keys, home, store)

    class Page(http.server.BaseHTTPRequestHandler):
        def log_message(self, *a): pass

        def reply(self, code, body, kind='application/json'):
            data = body.encode(); self.send_response(code); self.send_header('Content-Type', kind + '; charset=utf-8')
            self.send_header('Content-Length', str(len(data))); self.end_headers(); self.wfile.write(data)

        def do_GET(self):
            if self.path != secret_path: return self.reply(404, '{}')
            self.reply(200, PAGE, 'text/html')

        def do_POST(self):
            if not self.path.startswith(secret_path + '/') or self.headers.get('Origin', f'http://{self.headers["Host"]}') != f'http://{self.headers["Host"]}': return self.reply(404, '{}')
            body = json.loads(self.rfile.read(int(self.headers.get('Content-Length') or 0)) or b'{}')
            try:
                if self.path.endswith('/token'):
                    got = post(env, keys, '/link/token/create', {'client_name': 'dayplan', 'language': 'en', 'country_codes': ['US'], 'user': {'client_user_id': 'owner'},
                                                                 'products': list(products), 'optional_products': list(optional)})
                    return self.reply(200, json.dumps({'link_token': got['link_token']}))
                if self.path.endswith('/done'): return self.reply(200, json.dumps({'institution': done(body['public_token'], body.get('institution'))}, ensure_ascii=False))
                self.reply(404, '{}')
            except Exception as e: self.reply(200, json.dumps({'error': str(e)[:200]}, ensure_ascii=False))

    srv = http.server.ThreadingHTTPServer(('127.0.0.1', 0), Page)
    url = f'http://127.0.0.1:{srv.server_address[1]}{secret_path}'
    if open_page: threading.Timer(0.5, webbrowser.open, [url]).start()
    return srv, url


OUT_KINDS = {'TRANSFER_OUT': 'transfer_out', 'LOAN_PAYMENTS': 'transfer_out', 'BANK_FEES': 'fee'}
IN_KINDS = {'INCOME': 'income', 'TRANSFER_IN': 'transfer_in'}


def read(item, keys, token, cursor=None):
    """(balances, entries, cursor) of one linked bank. Transactions come from /transactions/sync, from the saved cursor."""
    env, name = item.get('env', 'production'), item['institution'] or item['item_id'][-6:]
    accounts = post(env, keys, '/accounts/get', {'access_token': token})['accounts']
    label = {a['account_id']: f"{a.get('name') or a['type']} {a.get('mask') or ''}".strip() for a in accounts}
    balances = []
    for a in accounts:
        b = a['balances']; cur = b.get('iso_currency_code') or b.get('unofficial_currency_code') or 'USD'
        if b.get('current') is not None: balances.append((label[a['account_id']] + (' 欠款' if a['type'] in ('credit', 'loan') else ''), cur, abs(float(b['current']))))
    if any(a['type'] == 'investment' for a in accounts):
        try:
            h = post(env, keys, '/investments/holdings/get', {'access_token': token})
            sec = {s['security_id']: s.get('ticker_symbol') or s.get('name') or '?' for s in h['securities']}
            for x in h['holdings']: balances.append((label.get(x['account_id'], '?') + ' ' + sec.get(x['security_id'], '?'), 'shares', float(x['quantity'] or 0)))
        except RuntimeError as e:
            if 'PRODUCTS_NOT' not in str(e) and 'ADDITIONAL_CONSENT' not in str(e): raise
    entries, more = [], True
    while more:
        got = post(env, keys, '/transactions/sync', {'access_token': token, **({'cursor': cursor} if cursor else {}), 'count': 500})
        for t in got['added']:
            if t.get('pending'): continue
            cat = ((t.get('personal_finance_category') or {}).get('primary') or '').upper(); amt = float(t['amount'])
            kind = OUT_KINDS.get(cat, 'spend') if amt > 0 else IN_KINDS.get(cat, 'refund' if cat else 'income')      # Plaid: positive is money out
            ref = f"plaid-{t['transaction_id']}"
            entries.append({'id': ref, 'at': (t.get('datetime') or t['date'])[:19], 'institution': f'plaid:{name}', 'account': label.get(t['account_id'], ''), 'kind': kind,
                            'amount': abs(amt), 'currency': t.get('iso_currency_code') or 'USD', 'counterparty': t.get('merchant_name') or t.get('name') or '',
                            'memo': cat.lower(), 'source': f"plaid:{item['item_id'][-12:]}", 'ref': ref})
        cursor, more = got['next_cursor'], got['has_more']
    return balances, [e for e in entries if e['amount'] > 0], cursor
