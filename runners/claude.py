"""Claude Code, headless. The model gets no tools and keeps no session."""
TITLE = 'Claude Code'
NEEDS = 'the `claude` command on PATH, logged in'


def command(cfg):
    cmd = ['claude', '-p', '--tools', '', '--strict-mcp-config', '--no-session-persistence', '--output-format', 'text']
    return cmd + (['--model', cfg['model']] if cfg.get('model') else [])
