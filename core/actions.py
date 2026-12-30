"""`do`: one command for each thing done more than once, such as sending a message or putting a file on the phone.

An action is a Python file in <your folder>/actions/. The first line of its docstring says what it does and is shown by `do`
alone. It runs as a program of its own, with DAYPLAN_HOME set and the remaining words as its arguments.
"""
import ast, os, subprocess, sys


def cli(words, home):
    found = {p.stem: p for p in sorted((home / 'actions').glob('*.py')) if not p.stem.startswith('_')}
    if not words:
        for name, path in found.items(): print(f"{name}：{(ast.get_docstring(ast.parse(path.read_text('utf-8'))) or '没有说明').splitlines()[0]}")
        if not found: print(f"还没有动作，在 {home / 'actions'} 里放一个 Python 文件")
        return 0
    if words[0] not in found: sys.exit(f"没有这个动作：{words[0]}。有的：{'、'.join(found) or '无'}")
    return subprocess.run([sys.executable, '-X', 'utf8', str(found[words[0]]), *words[1:]], env=dict(os.environ, DAYPLAN_HOME=str(home))).returncode
