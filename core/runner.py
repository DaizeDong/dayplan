"""Ask a language model one question and get its answer back as text.

Runners are plug-ins, one file in runners/ per way of reaching a model. The person names one, or several to try in
order, in config.json:

    "runner": {"use": "codex", "model": "gpt-5", "effort": "high"}
    "runner": [{"use": "llmcall"}, {"use": "claude", "model": "opus"}]      # the first that answers wins
    "runner": {"use": "command", "argv": ["my-llm", "--json"]}

A runner file has TITLE, NEEDS and one of:

    def command(cfg): return argv      # a program: prompt on standard input, answer printed or written to {out}
    def ask(prompt, cfg): return text  # anything else, such as an HTTP call

The model gets no tools: what it reads is other people's chats and mail, and its only way to act is the JSON it
returns, which core/store.py checks line by line. PLUGINS.md has the full contract.
"""
import json, os, pathlib, re, shutil, subprocess, tempfile

from . import plugins

HIDDEN = 0x08000000 if os.name == 'nt' else 0      # CREATE_NO_WINDOW: a background run must not flash console windows


def run_command(cmd, prompt, timeout):
    fd, name = tempfile.mkstemp(prefix='dayplan-answer-', suffix='.txt'); os.close(fd)      # an open handle cannot be deleted on Windows
    out = pathlib.Path(name)
    try:
        cmd = [str(x).replace('{out}', str(out)).replace('{timeout}', str(timeout)) for x in cmd]
        exe = shutil.which(cmd[0]) or cmd[0]
        if os.name == 'nt' and exe.lower().endswith(('.cmd', '.bat')): cmd = ['cmd', '/c', exe] + cmd[1:]      # npm shims
        else: cmd[0] = exe
        r = subprocess.run(cmd, input=prompt, capture_output=True, text=True, encoding='utf-8', errors='replace',
                           timeout=timeout + 60, creationflags=HIDDEN)
        answer = out.read_text(encoding='utf-8', errors='replace') if out.stat().st_size else r.stdout
        if r.returncode or not answer.strip():
            raise RuntimeError(f'退出码 {r.returncode}：{(r.stderr or r.stdout).strip()[-300:]}')
        return answer
    finally: out.unlink(missing_ok=True)


def ask(prompt, cfg=None, home=None):
    """The answer of the first runner in cfg that gives one. cfg: one entry, a list of entries, or nothing (Claude Code)."""
    chain, failed = (cfg if isinstance(cfg, list) else [cfg or {}]), []
    for entry in chain:
        name = entry.get('use') or ('command' if entry.get('argv') or entry.get('cmd') else 'claude')
        try:
            mod = plugins.load(name, home, 'runners')
            if hasattr(mod, 'ask'): answer = mod.ask(prompt, entry)
            else: answer = run_command(mod.command(entry), prompt, int(entry.get('timeout', 600)))
            if answer and answer.strip(): return answer
            failed.append(f'{name}：没有回答')
        except Exception as e: failed.append(f'{name}：{str(e)[:300]}')
    raise RuntimeError('模型没有回答（' + '；'.join(failed) + '）')


def as_json(answer):
    """The JSON object in an answer that may have words or a code fence around it."""
    m = re.search(r'```(?:json)?\s*(\{.*\})\s*```', answer, re.S)
    text = m.group(1) if m else answer[answer.find('{'):answer.rfind('}') + 1]
    return json.loads(text)
