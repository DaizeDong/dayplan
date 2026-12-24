"""OpenAI Codex CLI, read-only sandbox. The answer is taken from the file Codex writes its last message to."""
TITLE = 'Codex'
NEEDS = 'the `codex` command on PATH, logged in'


def command(cfg):
    cmd = ['codex', 'exec', '--skip-git-repo-check', '-s', 'read-only', '-o', '{out}']
    if cfg.get('model'): cmd += ['-m', cfg['model']]
    if cfg.get('effort'): cmd += ['-c', f'model_reasoning_effort="{cfg["effort"]}"']
    return cmd + ['-']      # the prompt comes on standard input
