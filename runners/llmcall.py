"""llmcall in judge mode: a chain of model backends behind one command."""
TITLE = 'llmcall'
NEEDS = 'the `llmcall` command on PATH'


def command(cfg):
    cmd = ['llmcall', '--mode', 'judge', '--timeout', '{timeout}']
    if cfg.get('model'): cmd += ['--model', cfg['model']]
    if cfg.get('effort'): cmd += ['--effort', cfg['effort']]
    return cmd
