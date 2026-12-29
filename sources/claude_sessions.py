"""What the person typed in their own Claude Code windows on this computer, and where each window left off.

These are their own words, so they are the best evidence there is, and the place where they correct the lists without
meaning to. Only what a person typed is read: no tool output, no message from another session, no pasted chat.
A line that looks like a secret or like something private is left out here, before anything reaches a model.

config: path (default: where Claude Code keeps its sessions), skip (session ids, or a regular expression on window names: never opened,
or never handed on), private (regular expression of lines to leave out).
"""
import datetime as dt, json, os, pathlib, re

TITLE = '他在 Claude 窗口里说的话'
NEEDS = 'Claude Code used on this computer'
TAIL = 2_000_000      # bytes read from the end of a session first; more only when they do not reach back far enough
SAID, LEFT_OFF, LINES = 300, 160, 40
TAGGED = re.compile(r'<([a-zA-Z][\w-]*)[^>]*>.*?</\1[^>]*>|<[a-zA-Z][\w-]*[^>]*/?>|\[(?:Image|Pasted text)[^\]]*\]', re.S)
PASTED = re.compile(r'\d{4}年\d{1,2}月\d{1,2}日 ?\d{1,2}:\d\d|\[\d{1,2}:\d\d(?::\d\d)?\]|\d{1,2}:\d\d\s*[AP]M|pasted_content')      # copied chats carry stamps
SECRET = re.compile(r'\b(?:sk|pk|rk|gh[opsu]|github_pat|xox[a-z]|glpat|hf|AKIA|AIza)[-_][\w-]{10,}|\beyJ[\w-]{10,}|BEGIN [A-Z ]*KEY'
                    r'|(?:密码|口令|密钥|令牌|passw\w*|pwd|secret|token|api.?key)\s*(?:[:：=]|是|为)\s*[\x21-\x7e]{4,}'
                    r'|(?:验证码|校验码|\bcode|\bcvv|\bcvc|有效期)\D{0,12}\d{3,8}', re.I | re.A)
PRIVATE = (r'喜欢[他她上]|恋爱|分手|暧昧|表白|男朋友|女朋友|男友|女友|伴侣|约会|想[他她]了|感情|情绪|难过|伤心|焦虑|抑郁|孤独|委屈|自卑|心理|内耗|失眠'
           r'|医生|医院|看病|吃药|医保|体检|减肥|睡眠|心率|血压|过敏|身体|爸|妈|父母|家人|家里|姐姐|哥哥|弟弟|妹妹|奶奶|爷爷|吵架|矛盾|闹翻|生气|气死|讨厌|谈心')


def local(stamp): return dt.datetime.fromisoformat(stamp.replace('Z', '+00:00')).timestamp()


def entries(file, back_to):
    """The entries of a session file, read from its end, reaching back to a moment or to the start of the file."""
    size, take = file.stat().st_size, TAIL
    while True:
        with open(file, 'rb') as f:
            f.seek(max(size - take, 0)); lines = f.read().split(b'\n')
        if take < size: lines = lines[1:]      # cut in the middle
        found = []
        for line in lines:
            if b'"type":"user"' in line and b'"tool_result"' in line: continue      # by far the most bytes
            try: found.append(json.loads(line))
            except ValueError: pass
        first = next((local(e['timestamp']) for e in found if e.get('timestamp')), None)
        if take >= size or (first is not None and first < back_to): return found
        take *= 4


def typed(e):
    """The text of an entry when a person typed it, also when it was queued while the window was busy. Else None."""
    if e.get('entrypoint') != 'cli' or e.get('isMeta') or e.get('isSidechain') or e.get('isCompactSummary'): return None
    queued = e.get('attachment') or {}
    if e.get('type') == 'user': origin, content = e.get('origin'), e['message']['content']
    elif queued.get('type') == 'queued_command': origin, content = queued.get('origin'), queued.get('prompt')
    else: return None
    if (origin or {}).get('kind') != 'human': return None
    if isinstance(content, list): content = '\n'.join(p.get('text', '') for p in content if p.get('type') == 'text')
    return content or None


def left_off(e):
    """The text a window ended a turn with, or None."""
    m = e.get('message') or {}
    if e.get('type') != 'assistant' or e.get('isSidechain') or m.get('stop_reason') != 'end_turn': return None
    return '\n'.join(p.get('text', '') for p in m.get('content') or [] if p.get('type') == 'text').strip() or None


def collect(since, cfg, ctx):
    root = pathlib.Path(cfg.get('path') or pathlib.Path(os.environ.get('CLAUDE_CONFIG_DIR') or pathlib.Path.home() / '.claude') / 'projects').expanduser()
    if not root.exists(): raise RuntimeError('这台电脑上没有 Claude Code 的会话记录，检查 config.json 里的 path')
    private = re.compile(cfg.get('private', PRIVATE) or r'(?!)')
    skip = cfg.get('skip') or []; skip = [skip] if isinstance(skip, str) else skip

    def own(text):
        """One line that may be handed on, or ''."""
        text = TAGGED.sub(' ', text)
        if PASTED.search(text) or SECRET.search(text) or private.search(text): return ''
        return ctx.mask(text, SAID)
    out = []
    for file in sorted(root.glob('*/*.jsonl'), key=lambda f: f.stat().st_mtime):
        if file.stat().st_mtime <= since or any(s in file.name for s in skip): continue
        name, said, end, spoke = '', [], '', False
        for e in entries(file, since - 86400):
            name = e.get('agentName') or e.get('customTitle') or name or e.get('aiTitle') or ''
            if not e.get('timestamp') or e.get('type') not in ('user', 'assistant', 'attachment'): continue
            at = local(e['timestamp'])
            if text := typed(e):
                spoke = True
                if at > since and len(text) < 1500 and (line := own(text)): said.append((at, line))
            elif at > since and (text := left_off(e)): end = at, text
        if any(re.search(s, name) for s in skip) or not spoke: continue      # a window nobody typed in is an agent's own
        clock = lambda at: f'{dt.datetime.fromtimestamp(at):%m-%d %H:%M}'
        lines = [f'{clock(at)} 我：{line}' for at, line in said[-LINES:]]
        if end and (line := own(re.sub(r'[#*`|]+', ' ', end[1])[:LEFT_OFF * 2])): lines.append(f'{clock(end[0])} 窗口结论：{line[:LEFT_OFF]}')
        if lines: out.append(f'## 窗口 {ctx.mask(name, 60) or file.stem[:8]}\n' + '\n'.join(lines))
    return '\n\n'.join(out)
