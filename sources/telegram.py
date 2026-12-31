"""Telegram: direct chats, groups the person created, plus `keep`. Read-only.

telethon may live in another Python, so this file runs itself as a child with that one.
config: python (one that has telethon), session (a logged-in .session file), api_id, api_hash (secret refs), keep [chat ids].
"""
import datetime as dt, json, os, pathlib, subprocess, sys, time

TITLE, WATCH_EVERY = 'Telegram', 300
NEEDS = 'a Python with telethon, a logged-in session file, API id and hash'


def need(cfg, name):
    p = pathlib.Path(cfg[name]).expanduser() if cfg.get(name) else None
    if not p or not p.exists(): raise RuntimeError(f'config.json 里 Telegram 的 {name} 没写，或者那个位置不存在')
    return p


def read(since, cfg, ctx, who=''):
    """Rows of chats. `who`: part of a chat's name."""
    python, session = need(cfg, 'python'), need(cfg, 'session')
    # Secrets go through the child's environment, never its command line.
    env = {**os.environ, 'TELEGRAM_API_ID': ctx.secret(cfg['api_id']), 'TELEGRAM_API_HASH': ctx.secret(cfg['api_hash'])}
    given = json.dumps({'since': since, 'session': str(session), 'keep': cfg.get('keep', []), 'who': who})
    r = subprocess.run([str(python), '-X', 'utf8', __file__, given], env=env, capture_output=True, text=True, encoding='utf-8', timeout=100)
    if r.returncode: raise RuntimeError(((r.stderr or r.stdout).strip().splitlines() or ['Telegram 没读到'])[-1][:160])
    return [tuple(json.loads(x)) for x in r.stdout.split('\n') if x.strip()]


def collect(since, cfg, ctx): return ctx.chat_text(read(since, cfg, ctx), cap=900), time.time()


def newer(since, cfg, ctx, who): return read(since, cfg, ctx, who)


def shown(m):
    """What a message says: its text, and a mark for what is not text. '' for notes like "joined the group"."""
    f, text = m.file, (m.message or '').strip()
    secs = f' {round(f.duration)} 秒' if f and f.duration else ''
    mark = '' if m.web_preview else (m.photo and '图片' or m.sticker and f'贴纸 {f.emoji or ""}' or m.voice and f'语音{secs}' or m.gif and '动图'
                                     or (m.video or m.video_note) and f'视频{secs}' or m.document and f'文件 {f.name or ""}'
                                     or m.poll and '投票' or m.geo and '位置' or m.contact and '名片')
    return ' '.join(filter(None, (f'[{mark.strip()}]' if mark else '', text)))


def child(given):
    import asyncio
    from telethon import TelegramClient
    from telethon.tl.types import User
    start = dt.datetime.fromtimestamp(int(given['since']), dt.timezone.utc)

    async def main():
        c = TelegramClient(given['session'], int(os.environ['TELEGRAM_API_ID']), os.environ['TELEGRAM_API_HASH'], receive_updates=False)
        await c.connect()
        if not await c.is_user_authorized(): sys.exit('Telegram 登录失效，要重新登录')
        me, todo, sem = await c.get_me(), [], asyncio.Semaphore(4)
        async for d in c.iter_dialogs(limit=300):
            if d.date and d.date < start:
                if d.pinned: continue
                break
            if given['who'] not in d.name: continue
            e = d.entity
            keep = not e.bot and e.id != 777000 if isinstance(e, User) else getattr(e, 'creator', False) or e.id in given['keep']    # 777000 sends login codes
            if keep: todo.append((d.name, e))

        async def one(name, e):
            async with sem:
                dm = isinstance(e, User)
                out, texts, asked = [], {}, {}
                async for m in c.iter_messages(e, limit=300):
                    if m.date < start: break
                    if not shown(m): continue
                    s = m.sender
                    who = ' '.join(filter(None, (getattr(s, 'first_name', None), getattr(s, 'last_name', None)))) or name
                    out.append(('dm' if dm else 'group', name, m.date.timestamp(), bool(m.out) or m.sender_id == me.id, who, shown(m)))
                    texts[m.id] = shown(m)
                    if m.reply_to_msg_id: asked[len(out) - 1] = m.reply_to_msg_id
                older = [i for i in set(asked.values()) if i not in texts][:100]
                texts.update({m.id: shown(m) for m in (await c.get_messages(e, ids=older) if older else []) if m})
                for at, i in asked.items():
                    if texts.get(i): out[at] = (*out[at][:5], f'{out[at][5]}（回复：{texts[i][:40]}）')
                return out[::-1]
        for rows in await asyncio.gather(*(one(*x) for x in todo)):
            for r in rows: print(json.dumps(r, ensure_ascii=False))
        await c.disconnect()
    asyncio.run(asyncio.wait_for(main(), 90))


if __name__ == '__main__':
    sys.path.pop(0)      # this folder's file names must not shadow anything telethon imports
    child(json.loads(sys.argv[1]))
