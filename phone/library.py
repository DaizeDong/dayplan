"""What the apps on the phone hold, in one local table that can be searched.
usage: library.py add <export file>...  |  find <words>  |  new <hours>  |  count
Each reader takes the files of one app and gives rows: (id, unix time, chat, who, text). who is '我' for the person.
Readers of one's own go into the Python file named by the setting "readers"; it is run here, so it uses reader, sql and fields as below."""
import collections, datetime as dt, json, pathlib, re, sqlite3, sys, tempfile, time
sys.path.insert(0, str(pathlib.Path(__file__).parent))
import settings

READERS = {}


def reader(package, name, wants):
    def add(f): READERS[package] = (name, re.compile(wants), f); return f
    return add


def sql(files, pattern, query, *args):
    """Rows of a query on each database whose name fits; its write-ahead log is taken along."""
    for name in [n for n in files if re.search(pattern, n) and files[n][:15] == b'SQLite format 3']:
        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as d:
            p = pathlib.Path(d) / 'd'; p.write_bytes(files[name])
            for tail in ('-wal', '-journal'):
                if files.get(name + tail): (pathlib.Path(d) / ('d' + tail)).write_bytes(files[name + tail])
            c = sqlite3.connect(p); c.text_factory = lambda b: b.decode('utf-8', 'replace')
            try: yield from ((name, *r) for r in c.execute(query, args).fetchall())
            finally: c.close()


def fields(b):
    """(number, value) of a protobuf message."""
    i, n = 0, len(b)
    def varint(i):
        r = s = 0
        while True:
            x = b[i]; i += 1; r |= (x & 127) << s; s += 7
            if x < 128: return r, i
    while i < n:
        k, i = varint(i); w = k & 7
        if w == 0: v, i = varint(i)
        elif w == 2: size, i = varint(i); v = b[i:i + size]; i += size
        else: size = 8 if w == 1 else 4; v = b[i:i + size]; i += size
        yield k >> 3, v


@reader('com.miui.notes', '小米便签', r'miui_bak/_tmp_bak$')
def notes(files):
    for b in files.values():
        for _, book in fields(b):
            if not isinstance(book, bytes): continue
            for k, note in fields(book):
                if k != 2: continue
                f = dict(fields(note)); text = re.sub(r'<[^>]+>', '', f.get(8, b'').decode('utf-8', 'replace').replace('&nbsp;', ' ')).strip()
                if text: yield str(f.get(5)), f.get(6, 0) / 1000, f.get(14, b'').decode('utf-8', 'replace'), '我', text


@reader('mark.via', 'Via 浏览器', r'/db/via(-wal|-journal)?$')
def via(files):
    for _, url, title, at in sql(files, r'/via$', 'SELECT url, title, updated_at FROM history'): yield url, at, re.sub(r'^\w+://([^/]+).*', r'\1', url), '我', f'{title or ""} {url[:300]}'.strip()


@reader('com.openai.chatgpt', '手机 ChatGPT', r'_conversations\.db(-wal)?$')
def chatgpt(files):
    titles = {i: json.loads(c).get('title') or '' for _, i, c in sql(files, r'_conversations\.db$', 'SELECT id, conversation FROM DBConversation')}
    parts = collections.defaultdict(list)
    for _, m, talk, k, chunk in sql(files, r'_conversations\.db$', 'SELECT messageId, conversationId, chunkIndex, chunk FROM DBMessageChunk'): parts[m, talk].append((k, chunk if isinstance(chunk, bytes) else chunk.encode()))
    for (m, _), p in parts.items():
        j = json.loads(b''.join(c for _, c in sorted(p))); body = j.get('content') or {}
        when = j.get('created_date') or j.get('modification_date')
        if j.get('role') not in ('User', 'Assistant') or body.get('type') != 'markdown' or not body.get('content') or not when: continue
        yield m, dt.datetime.fromisoformat(when.replace('Z', '+00:00')).timestamp(), titles.get(j.get('conversation_id'), ''), '我' if j['role'] == 'User' else 'ChatGPT', body['content']


def stamp(iso): return dt.datetime.fromisoformat(iso.replace('Z', '+00:00')).timestamp()


@reader('com.eg.android.AlipayGphone', '支付宝', r'db/messagebox\.db(-wal|-journal)?$')
def alipay(files):
    """Payment results, receipts and service notices. Texts sit in small JSON objects whose field names vary by template."""
    def words(j):
        if isinstance(j, dict):
            for k, v in j.items():
                name = str(j.get(k.replace('Msg', 'Name'), '') or '') if k.startswith('assistMsg') else ''
                if k == 'content' or k.startswith(('assistMsg', 'topText', 'topSubContent', 'leftSubContent', 'mainTitle', 'subTitle')):
                    if isinstance(v, str) and v.strip() and v.strip()[0] not in '{[': yield f'{name}：{v.strip()}' if name else v.strip()
    for _, i, title, body, home, extra, at in sql(files, r'messagebox\.db$', 'SELECT msgId, title, content, homePageTitle, extraInfo, gmtCreate FROM service_message'):
        out = [(home or '').strip()]
        for raw in (body, extra):
            try: out += words(json.loads(raw or '{}'))
            except ValueError: out.append((raw or '').strip())
        text = '；'.join(dict.fromkeys(x for x in out if x))
        if text: yield i, at / 1000, title or '', title or '支付宝', text


@reader('com.netease.cloudmusic', '网易云音乐', r'db/cloudmusic\.db(-wal|-journal)?$')
def netease(files):
    for _, i, at, raw in sql(files, r'cloudmusic\.db$', 'SELECT resource_id, play_timestamp, resource_content FROM play_history_new WHERE resource_type = 1'):
        j = json.loads(raw or '{}'); who = '、'.join(a.get('name') or '' for a in j.get('artists') or [])
        yield str(i), at / 1000, who, '我', f"{j.get('musicName') or j.get('name') or ''} {who}".strip()


@reader('com.okinc.okex.gp', 'OKX 客服和聊天', r'(in_house_im_[0-9a-f]+|IMCoreDB[^/]*\.sqlite)(-wal|-journal)?$')
def okx(files):
    rows = []
    for name in files:      # one database per account; an account without chats has no message table
        for pattern, query in ((r'in_house_im_[0-9a-f]+$', 'SELECT messageId, channelId, senderNickname, textContent, sendTime FROM message WHERE textContent <> ""'),
                               (r'IMCoreDB[^/]*\.sqlite$', 'SELECT message_id, channel_id, sender_nickname, text_content, send_time FROM message WHERE text_content <> ""')):
            if re.search(pattern, name) and next(sql(files, re.escape(name) + '$', "SELECT 1 FROM sqlite_master WHERE name = 'message'"), None): rows += sql(files, re.escape(name) + '$', query)
    for _, i, room, who, text, at in rows: yield str(i), at / 1000, str(room), who or '对方', text


@reader('com.instagram.android', 'Instagram 私信', r'db/direct\.db(-wal|-journal)?$')
def instagram(files):
    names = {}
    for _, raw in sql(files, r'direct\.db$', 'SELECT thread_info FROM threads'):
        for u in json.loads(raw).get('recipients') or []: names[str(u.get('pk') or u.get('id') or u.get('user_id') or '')] = u.get('username') or ''
    for _, i, me, room, other, at, kind, text, raw in sql(files, r'direct\.db$', 'SELECT server_item_id, user_id, thread_id, recipient_ids, timestamp, message_type, text, message FROM messages'):
        sender = str(json.loads(raw or '{}').get('user_id') or ''); chat = names.get(str(other)) or str(room)
        yield str(i), at / 1e6, chat, '我' if sender == str(me) else names.get(sender) or chat, text or f'[{kind}]'


@reader('com.linkedin.android', 'LinkedIn 私信', r'messenger-sdk(-wal|-journal)?$')
def linkedin(files):
    def words(v): return (v.get('text') or '') if isinstance(v, dict) else str(v or '')
    names = {}
    for _, urn, raw in sql(files, r'messenger-sdk$', 'SELECT entityUrn, entityData FROM ParticipantsData'):
        kind = next((v for v in (json.loads(raw).get('participantType') or {}).values() if isinstance(v, dict)), {})
        names[urn] = ' '.join(filter(None, (words(kind.get('firstName')), words(kind.get('lastName'))))) or words(kind.get('name'))
    for _, urn, room, who, raw, at in sql(files, r'messenger-sdk$', 'SELECT entityUrn, conversationUrn, senderUrn, entityData, deliveredAt FROM MessagesData'):
        text = words(json.loads(raw).get('body'))
        if text: yield urn, at / 1000, room[-24:], names.get(who) or '对方', text


def table():
    db = settings.load()['database']; db.parent.mkdir(parents=True, exist_ok=True); c = sqlite3.connect(db, timeout=30)
    c.execute('CREATE TABLE IF NOT EXISTS items(app TEXT, id TEXT, at REAL, chat TEXT, who TEXT, text TEXT, seen REAL, PRIMARY KEY(app, id)) WITHOUT ROWID'); return c


def add(package, files):
    """Put one app's rows into the table. Returns (all, new or changed)."""
    name, _, read = READERS[package]; c, now, n, fresh = table(), time.time(), 0, 0
    with c:
        for i, at, chat, who, text in read(files):
            n += 1; fresh += c.execute('INSERT INTO items VALUES(?,?,?,?,?,?,?) ON CONFLICT(app, id) DO UPDATE SET at=excluded.at, chat=excluded.chat, who=excluded.who, text=excluded.text, '
                               'seen=CASE WHEN text<>excluded.text THEN excluded.seen ELSE seen END WHERE text<>excluded.text OR chat<>excluded.chat OR who<>excluded.who',      # a better name is no news
                                       (name, i, at, chat, who, text, now)).rowcount
    c.close(); return n, fresh


def show(rows):
    for app, at, chat, who, text in rows:
        words = re.sub(r'\s+', ' ', text)[:220]; print(f"{dt.datetime.fromtimestamp(at):%Y-%m-%d %H:%M} {app}{' · ' + chat if chat else ''} · {who}：{words}")


def own_readers():
    path = settings.load().get('readers')
    if path: f = pathlib.Path(settings.load()['home']) / pathlib.Path(path).expanduser(); exec(compile(f.read_text('utf-8'), str(f), 'exec'), globals())


own_readers()


if __name__ == '__main__':
    sys.stdout.reconfigure(encoding='utf-8'); what, *rest = settings.arguments()
    if what == 'add':
        from unpack import members
        for f in rest:
            package = pathlib.Path(f).stem; wants = READERS[package][1]; t = time.time(); files = {n: b for n, b in members(f, lambda n, s: wants.search(n))}
            print(READERS[package][0], '共 %d 条，新 %d 条' % add(package, files), f'{time.time() - t:.1f} 秒')
    elif what == 'find': show(table().execute('SELECT app, at, chat, who, text FROM items WHERE ' + ' AND '.join(['(text LIKE ? OR chat LIKE ?)'] * len(rest)) + ' ORDER BY at DESC LIMIT 60', [x for w in rest for x in (f'%{w}%',) * 2]))
    elif what == 'new': show(table().execute('SELECT app, at, chat, who, text FROM items WHERE at > ? ORDER BY at', (time.time() - float(rest[0]) * 3600,)))
    elif what == 'count':
        for r in table().execute("SELECT app, count(*), strftime('%Y-%m-%d', min(at), 'unixepoch', 'localtime'), strftime('%Y-%m-%d %H:%M', max(at), 'unixepoch', 'localtime') FROM items GROUP BY app ORDER BY 2 DESC"): print(*r)