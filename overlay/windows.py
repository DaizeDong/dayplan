"""Which window was in front and for how long, one JSON line each, for a person who wants to know where the day went.

Off unless config.json has `window_log`: the file to write. It stays on this computer. Private browser windows are kept
without their title. Time without mouse or keyboard for three minutes does not count.
"""
import ctypes, json, pathlib, re, time

AWAY, SHORT = 180, 10      # seconds
PRIVATE = re.compile(r'InPrivate|Incognito|Private Browsing|无痕|隐私浏览')


def front():
    """(program, title) of the window in front, or None when nobody is at the computer."""
    from ctypes import wintypes as w
    u, k = ctypes.WinDLL('user32'), ctypes.WinDLL('kernel32')

    class Last(ctypes.Structure): _fields_ = [('size', w.UINT), ('tick', w.DWORD)]
    last = Last(ctypes.sizeof(Last)); u.GetLastInputInfo(ctypes.byref(last))
    if ((k.GetTickCount() - last.tick) & 0xffffffff) / 1000 > AWAY: return None
    u.GetForegroundWindow.restype = w.HWND; u.GetWindowTextW.argtypes = [w.HWND, w.LPWSTR, ctypes.c_int]
    u.GetWindowThreadProcessId.argtypes = [w.HWND, ctypes.POINTER(w.DWORD)]
    k.OpenProcess.restype = w.HANDLE; k.CloseHandle.argtypes = [w.HANDLE]
    k.QueryFullProcessImageNameW.argtypes = [w.HANDLE, w.DWORD, w.LPWSTR, ctypes.POINTER(w.DWORD)]
    h, text, pid, name, size = u.GetForegroundWindow(), ctypes.create_unicode_buffer(300), w.DWORD(), ctypes.create_unicode_buffer(500), w.DWORD(500)
    if not h: return None
    u.GetWindowTextW(h, text, 300); u.GetWindowThreadProcessId(h, ctypes.byref(pid))
    p = k.OpenProcess(0x1000, False, pid.value)      # may only ask for the name
    if p: k.QueryFullProcessImageNameW(p, 0, name, ctypes.byref(size)); k.CloseHandle(p)
    return pathlib.PureWindowsPath(name.value).stem, '' if PRIVATE.search(text.value) else text.value


class Log:
    def __init__(self, path): self.path, self.now, self.since, self.seen = pathlib.Path(path).expanduser(), None, 0, 0

    def sample(self):
        """Called every few seconds. Writes a line when the window changes."""
        t, now = time.time(), front()
        if now == self.now and t - self.seen < 60: self.seen = t; return      # a longer gap means the computer slept
        if self.now and self.seen - self.since >= SHORT:
            self.path.parent.mkdir(parents=True, exist_ok=True)
            with open(self.path, 'a', encoding='utf-8') as f: f.write(json.dumps([round(self.since), round(self.seen), *self.now], ensure_ascii=False) + '\n')
        self.now, self.since, self.seen = now, t, t
