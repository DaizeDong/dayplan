"""Open one app's export: a short header, then the Android backup format (zlib or plain) around a tar."""
import io, pathlib, sys, tarfile, zlib
sys.path.insert(0, str(pathlib.Path(__file__).parent))
import sealed, settings


class Inflate(io.RawIOBase):
    def __init__(self, f): self.f, self.z, self.left = f, zlib.decompressobj(), b''
    def readable(self): return True
    def readinto(self, b):
        while not self.left:
            raw = self.f.read(1 << 20)
            if not raw: return 0
            self.left = self.z.decompress(raw)
        n = min(len(b), len(self.left)); b[:n] = self.left[:n]; self.left = self.left[n:]; return n


def members(path, want=lambda name, size: True):
    """(name, bytes) of the files inside whose name and size are wanted."""
    with (sealed.opened(path) if str(path).endswith('.sealed') else open(path, 'rb')) as f:
        for _ in range(12):
            if f.readline(4096).startswith(b'ANDROID BACKUP'): break
        else: raise ValueError(f'{path}: no backup header')
        f.readline(); packed, cipher = f.readline().strip() == b'1', f.readline().strip()
        if cipher != b'none': raise ValueError(f'{path}: encrypted')
        src = io.BufferedReader(Inflate(f), 1 << 20) if packed else f
        with tarfile.open(fileobj=src, mode='r|', errorlevel=0) as t:
            for m in t:
                if m.isfile() and want(m.name, m.size): yield m.name, t.extractfile(m).read()


if __name__ == '__main__':
    sys.stdout.reconfigure(encoding='utf-8')
    for n, d in members(settings.arguments()[0]): print(len(d), n, 'SQLite' if d[:15] == b'SQLite format 3' else '')
