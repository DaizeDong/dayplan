"""Ask the model for the exam, through the same runner dayplan uses (runners/llmcall.py) and always over one line, so
two versions are never compared over different lines. Every call is counted, at most six run at once over all
processes, three after repeated failures, and the answer is kept, so the same question is paid for once.
A failure raises; it never becomes an empty answer.
"""
import contextlib, hashlib, importlib.util, json, os, pathlib, sqlite3, time

STATE = pathlib.Path(os.environ.get('DAYPLAN_EXAM_STATE') or pathlib.Path(os.environ.get('LOCALAPPDATA') or pathlib.Path.home()) / 'dayplan-connect')
ANSWERS, SLOTS = STATE / 'answers', STATE / 'slots'
LINE = 'cc'
CALL_LIMIT, AT_ONCE, AFTER_FAILURES, TIMEOUT = 1500, 6, 3, 420
spec = importlib.util.spec_from_file_location('exam_runner', pathlib.Path(__file__).resolve().parent.parent / 'runners' / 'llmcall.py')      # never the played version's
runner = importlib.util.module_from_spec(spec); spec.loader.exec_module(runner)
for name in [k for k in os.environ if k.startswith(('CLAUDE', 'ANTHROPIC')) and k != 'CLAUDE_CONFIG_DIR']: del os.environ[name]      # nothing of the session this was started from


class ModelFailure(Exception):
    pass


def ledger():
    STATE.mkdir(parents=True, exist_ok=True)
    book = sqlite3.connect(STATE / 'calls.sqlite', timeout=60)
    book.execute('CREATE TABLE IF NOT EXISTS calls (at TEXT, model TEXT, purpose TEXT, seconds REAL, line TEXT, ok INTEGER)')
    return book


def calls_used():
    with contextlib.closing(ledger()) as book: return book.execute('SELECT count(*) FROM calls').fetchone()[0]


def book_call(model, purpose):
    """Write the call down before it is made, so a killed run is counted too. Returns its row."""
    with contextlib.closing(ledger()) as book, book:
        book.execute('BEGIN IMMEDIATE')
        if book.execute('SELECT count(*) FROM calls').fetchone()[0] >= CALL_LIMIT: raise ModelFailure(f'调用次数已到上限 {CALL_LIMIT}')
        return book.execute("INSERT INTO calls VALUES (datetime('now', 'localtime'), ?, ?, NULL, ?, 0)", (model, purpose, LINE)).lastrowid


def places():
    """How many calls may run now: fewer once three of the last six finished calls failed."""
    with contextlib.closing(ledger()) as book:
        last = [ok for ok, in book.execute('SELECT ok FROM calls WHERE line = ? AND seconds IS NOT NULL ORDER BY rowid DESC LIMIT 6', (LINE,))]
    return AFTER_FAILURES if last.count(0) >= 3 else AT_ONCE


@contextlib.contextmanager
def slot():
    """One of the places, held across processes. The system frees it when a process dies."""
    import msvcrt
    SLOTS.mkdir(parents=True, exist_ok=True)
    while True:
        for n in range(places()):
            held = open(SLOTS / str(n), 'a+b')
            try: held.seek(0); msvcrt.locking(held.fileno(), msvcrt.LK_NBLCK, 1)
            except OSError: held.close(); continue
            try: yield
            finally: held.seek(0); msvcrt.locking(held.fileno(), msvcrt.LK_UNLCK, 1); held.close()
            return
        time.sleep(0.5)


def call(prompt, model, effort, purpose):
    with slot():
        row, start, answer, problem = book_call(model, purpose), time.time(), '', ''
        try: answer = runner.ask(prompt, {'chain': [LINE], 'model': model, 'effort': effort, 'timeout': TIMEOUT})
        except Exception as e: problem = f'{type(e).__name__}：{str(e)[:300]}'
        with contextlib.closing(ledger()) as book, book:
            book.execute('UPDATE calls SET seconds = ?, ok = ? WHERE rowid = ?', (time.time() - start, int(bool(answer.strip())), row))
    if not answer.strip(): raise ModelFailure(problem or '没有回答')
    return answer


def ask(prompt, model='sonnet', effort='medium', purpose='', sample=1, tries=3):
    """The answer as text. The same question with the same sample number is answered from the saved copy."""
    key = hashlib.sha256(json.dumps([LINE, model, effort, sample, prompt], ensure_ascii=False).encode()).hexdigest()[:32]
    saved = ANSWERS / f'{key}.txt'
    if saved.exists(): return saved.read_text(encoding='utf-8')
    for left in reversed(range(tries)):
        try: answer = call(prompt, model, effort, purpose); break
        except ModelFailure as e:
            if not left or '上限' in str(e): raise
            time.sleep(10)
    ANSWERS.mkdir(parents=True, exist_ok=True); saved.write_text(answer, encoding='utf-8')
    return answer
