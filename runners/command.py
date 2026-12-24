"""Any program that reads the prompt on standard input and prints the answer.

config: argv (the command as a list). `{out}` in it becomes a file the program may write the answer to instead of
printing it; `{timeout}` becomes the time limit in seconds.
"""
TITLE = 'A command'
NEEDS = 'argv: the command as a list'


def command(cfg):
    argv = cfg.get('argv') or cfg.get('cmd')
    if not argv: raise RuntimeError('runner "command" needs argv')
    return list(argv)
