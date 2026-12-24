"""A folder of notes or exported text: every file added or changed since the last read. The simplest source, and
the one to copy when writing a new one."""
import pathlib

TITLE = '文件夹'
NEEDS = 'path：文件夹的位置；可选 glob（默认 *.md 和 *.txt）、cap（每个文件最多读多少字，默认 4000）'


def collect(since, cfg, ctx):
    root, out = pathlib.Path(cfg['path']).expanduser(), []
    if not root.is_absolute(): root = ctx.home / root
    if not root.exists(): raise RuntimeError(f'找不到文件夹 {root}')
    for pat in cfg.get('glob', ['*.md', '*.txt']):
        for f in sorted(root.glob(pat)):
            if f.stat().st_mtime > since:
                out.append(f'## {f.name}\n' + '\n'.join(ctx.mask(l, 400) for l in f.read_text(encoding='utf-8', errors='replace')[:cfg.get('cap', 4000)].splitlines() if l.strip()))
    return '\n\n'.join(out)
