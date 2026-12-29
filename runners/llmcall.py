"""llmcall: a chain of ways to reach a model behind one call. The chain is llmcall's own unless "chain" names one.

Asked in its text mode, which gives the model no tools and keeps no session. Its judge mode leaves Claude Code's tools
on, and with a permissive settings file they run unasked while the model reads other people's messages.
"""
TITLE = 'llmcall'
NEEDS = 'the `llmcall` package installed for this Python'


def ask(prompt, cfg):
    import llmcall
    r = llmcall.call(prompt, chain=cfg.get('chain'), mode='text', model=cfg.get('model'), effort=cfg.get('effort'),
                     timeout=float(cfg.get('timeout', 600)), gateway_best=not cfg.get('model'))      # a named model is kept as named
    if not r: raise RuntimeError(r.error or 'no answer')
    return r.text
