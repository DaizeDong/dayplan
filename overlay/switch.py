"""Whether the strip is on the desktop, and putting it there or taking it away from another program.

The panel uses this too, so nothing here needs tkinter.
"""
import ctypes, hashlib, os, pathlib, subprocess, sys, time

REPO = pathlib.Path(__file__).resolve().parents[1]
WIN = os.name == 'nt'


def off(home): return home / 'overlay-off'      # an open strip closes itself while this file exists


def name(home): return 'dayplan-overlay-' + hashlib.sha1(str(home.resolve()).lower().encode()).hexdigest()[:12]


def claim(home):
    """Claim the one overlay of this folder. Returns something to hold on to, or None when one is already open."""
    if WIN:
        k = ctypes.WinDLL('kernel32', use_last_error=True)
        ctypes.set_last_error(0)
        handle = k.CreateMutexW(None, False, name(home))
        return None if ctypes.get_last_error() == 183 else handle      # 183: it exists already
    import fcntl
    f = open(home / 'overlay.lock', 'w')
    try: fcntl.flock(f, fcntl.LOCK_EX | fcntl.LOCK_NB); return f
    except OSError: return None


def is_open(home):
    if not WIN:
        f = claim(home)
        if f: f.close()
        return f is None
    k = ctypes.WinDLL('kernel32'); k.OpenMutexW.restype = ctypes.c_void_p
    handle = k.OpenMutexW(0x00100000, False, name(home))      # the right to wait on it, the least one can ask for
    if handle: k.CloseHandle(ctypes.c_void_p(handle))
    return bool(handle)


def spawn(home, command, log):
    """Start `dayplan.py <command>` without a console, on its own, so it outlives the caller. None when it did not start."""
    exe = pathlib.Path(sys.executable)
    if exe.name.lower() == 'pythonw.exe': exe = exe.with_name('python.exe')
    cmd = [str(exe), '-X', 'utf8', str(REPO / 'dayplan.py'), '--home', str(home), *command]
    try:
        with open(log, 'wb') as f:
            # hidden console, own group; first try to leave the caller's job
            for more in ({'creationflags': 0x09000200}, {'creationflags': 0x08000200}) if WIN else ({'start_new_session': True},):
                try: return subprocess.Popen(cmd, stdin=subprocess.DEVNULL, stdout=f, stderr=f, **more)
                except OSError: continue
    except OSError: pass


def turn(home, on):
    """Open the strip or close it, and come back when that has happened. ValueError with one sentence when it has not."""
    if on:
        off(home).unlink(missing_ok=True)
        if not is_open(home): spawn(home, ['overlay'], home / 'overlay.log')
    else: off(home).touch()
    for _ in range(40):
        if is_open(home) == on: return
        time.sleep(.2)
    raise ValueError('悬浮条没打开' if on else '悬浮条没关掉')
