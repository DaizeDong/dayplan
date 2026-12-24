"""The person's papers on OpenReview that changed since the last read: title, where they stand among the authors,
and the venue or decision. Author position is what tells an own paper from one where the person is only listed."""
import datetime as dt, json, urllib.error, urllib.parse, urllib.request

TITLE = 'OpenReview 论文'
NEEDS = 'user：登录邮箱；password：密码（或密码的引用）'
EVERY = 6 * 3600


def call(url, data=None, token=None):
    head = {'Content-Type': 'application/json', 'User-Agent': 'Mozilla/5.0', **({'Authorization': 'Bearer ' + token} if token else {})}
    req = urllib.request.Request(url, data=json.dumps(data).encode() if data else None, headers=head)
    try:
        with urllib.request.urlopen(req, timeout=30) as r: return json.load(r)
    except urllib.error.HTTPError as e:
        raise RuntimeError('OpenReview 登录不上，密码可能改了' if e.code in (400, 401) else f'OpenReview 拒绝了（{e.code}）') from None


def collect(since, cfg, ctx):
    r = call('https://api2.openreview.net/login', {'id': cfg['user'], 'password': ctx.secret(cfg['password'])})
    token, me, out = r['token'], r['user']['profile']['id'], []
    for base in ('https://api2.openreview.net', 'https://api.openreview.net'):      # new and old venues
        for x in call(f'{base}/notes?content.authorids={urllib.parse.quote(me)}&limit=200', token=token).get('notes', []):
            when = (x.get('mdate') or x.get('tmdate') or 0) / 1000
            if when <= since: continue
            c = x.get('content', {}); get = lambda k: c[k].get('value') if isinstance(c.get(k), dict) else c.get(k)
            ids = get('authorids') or []      # hidden while a paper is under blind review
            place = f'第 {ids.index(me) + 1} 作者（共 {len(ids)} 位）' if me in ids else '作者位次看不到（在审）'
            out.append(f"{dt.datetime.fromtimestamp(when):%m-%d} {str(get('title'))[:90]} | {place} | {get('venue') or get('venueid') or '没写去向'}")
    return '\n'.join(sorted(set(out)))
