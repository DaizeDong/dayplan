"""The money ledger as a source: once a day it books the new mail notices (docs/MONEY.md) and reports the payments
that fall due soon, so they reach the lists. It reports nothing else: balances and spending stay in the ledger.

config: days (how far ahead a payment is reported, default 7). It needs the `gmail` entries of "sources". It also runs `money pull` when money/pull.json exists.
"""
import contextlib, datetime as dt, io

from money import cli, ledger, pull

TITLE = '要付的钱'
NEEDS = 'the gmail entries of "sources"; optionally money/upcoming.json in your folder'
EVERY = 86400


def collect(since, cfg, ctx):
    try:
        with contextlib.redirect_stdout(io.StringIO()): cli.sync(ctx.home, ctx.config)
    except SystemExit as e: raise RuntimeError(str(e)) from None
    pull.pull(ctx.home, ctx, say=lambda line: None)      # each pulled source keeps its own state; one that fails is marked, not fatal
    warn = [f"要马上看：{a['name']} 在 {a['at'][:10]} 有一笔 {a['currency']} 转去了 {a['to']}，这个地址和常用地址首尾一样，可能是转错到仿冒地址了" for a in pull.alerts(ctx.home)]
    due = [u for u in ledger.upcoming(ctx.home, dt.date.today(), int(cfg.get('days', 7))) + pull.expiring(ctx.home, dt.date.today()) if u['days'] >= 0]
    return '\n'.join(warn + [f"{u['due']} {'到期' if u.get('key') else '要付'}：{u['what']}" + (f"，{u['amount']:,.2f} {u['currency']}".rstrip() if u['amount'] else '') for u in due])
