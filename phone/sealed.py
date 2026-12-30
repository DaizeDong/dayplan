"""One encrypted file: 8 random bytes, then blocks of [length][AES-GCM]. The last block is marked, so a cut-off file is noticed."""
import functools, hashlib, io, os, struct
from cryptography.hazmat.primitives.ciphers.aead import AESGCM

SIZE = 4 << 20


@functools.cache
def cipher():
    import settings
    return AESGCM(hashlib.sha256(settings.load()['secret']().encode()).digest())


class Writer:
    """A file to write into; close() marks the end."""
    def __init__(self, path): self.f, self.lead, self.n, self.buf = open(path, 'wb'), os.urandom(8), 0, bytearray(); self.f.write(self.lead)
    def write(self, b):
        self.buf += b
        while len(self.buf) > SIZE: self._block(bytes(self.buf[:SIZE]), b''); del self.buf[:SIZE]
        return len(b)
    def _block(self, b, mark): c = cipher().encrypt(self.lead + struct.pack('>I', self.n), b, mark); self.f.write(struct.pack('>I', len(c)) + c); self.n += 1
    def close(self): self._block(bytes(self.buf), b'end'); self.f.close()


class Reader(io.RawIOBase):
    def __init__(self, path): self.f = open(path, 'rb'); self.lead, self.n, self.left, self.end = self.f.read(8), 0, b'', False
    def readable(self): return True
    def readinto(self, b):
        if not self.left:
            if self.end: return 0
            head = self.f.read(4)
            if len(head) < 4: raise EOFError('file is cut off')
            c, nonce = self.f.read(struct.unpack('>I', head)[0]), self.lead + struct.pack('>I', self.n); self.n += 1
            here = self.f.tell(); self.end = not self.f.read(1); self.f.seek(here)
            self.left = memoryview(cipher().decrypt(nonce, c, b'end' if self.end else b''))
        k = min(len(b), len(self.left)); b[:k] = self.left[:k]; self.left = self.left[k:]; return k


def opened(path): return io.BufferedReader(Reader(path), 1 << 20)
