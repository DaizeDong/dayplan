"""Export the private data of the phone's apps through its own backup service: one encrypted file per app, nothing readable on disk.
usage: apps.py <serial> <target folder> <package>...
Pictures, videos and program files are left out; their names and sizes are kept in _left_out.jsonl inside each export.
The service stops an app of the store while it is read and starts it again; built-in apps keep running. Results go to _log.jsonl."""
import io, json, os, pathlib, re, subprocess, sys, tarfile, time
sys.path.insert(0, str(pathlib.Path(__file__).parent))
import sealed, settings

ADB = settings.load()["adb"]
RUN = 'CLASSPATH=/data/local/tmp/appdata.zip app_process / AppData - {} 2>/data/local/tmp/ad/err'
LEFT = re.compile(r'(?i)\.(jpe?g|png|webp|gif|heic|avif|bmp|mp4|mov|mkv|webm|flv|ts|m4s|so|apk|dex|odex|vdex|jar|ttf|otf|wasm|bundle|pag|lottie|svga|mnn|tflite|onnx|cnt|exo)$')
MEDIA = re.compile(rb'\xff\xd8\xff|\x89PNG|GIF8|RIFF....WEBP|....ftyp|wxgf|\x7fELF|dex\n|\x1aE\xdf\xa3', re.S)


def shell(serial, command): return subprocess.run([ADB, '-s', serial, 'exec-out', command], capture_output=True, stdin=subprocess.DEVNULL, timeout=60).stdout.decode('utf-8', 'replace')


def ready(serial):
    """Put the small program on the phone when it is not there yet (its source is AppData.java)."""
    if 'appdata.zip' in shell(serial, 'mkdir -p /data/local/tmp/ad; ls /data/local/tmp'): return
    subprocess.run([ADB, '-s', serial, 'push', str(pathlib.Path(__file__).with_name('appdata.zip')), '/data/local/tmp/appdata.zip'], check=True, capture_output=True, stdin=subprocess.DEVNULL, timeout=60)


def export(serial, target, package):
    ready(serial)
    t0, part, kept, left, whole = time.time(), target / (package + '.part'), [0, 0], [], False
    p = subprocess.Popen([ADB, '-s', serial, 'exec-out', RUN.format(package)], stdout=subprocess.PIPE, stdin=subprocess.DEVNULL, bufsize=1 << 20)
    out = sealed.Writer(part)
    try:
        for _ in range(12):
            line = p.stdout.readline(4096); out.write(line)
            if line.startswith(b'ANDROID BACKUP'): break
        else: raise ValueError('no backup header')
        head = [p.stdout.readline() for _ in range(3)]; out.write(b''.join(head))
        if head[1:] != [b'0\n', b'none\n']: raise ValueError(f'packed or encrypted: {head}')
        with tarfile.open(fileobj=p.stdout, mode='r|', errorlevel=0, bufsize=1 << 20) as src, tarfile.open(fileobj=out, mode='w|', format=tarfile.PAX_FORMAT) as dst:
            for m in src:
                if not m.isfile(): continue
                f = src.extractfile(m); first = f.read(16) if m.size else b''
                if LEFT.search(m.name) or MEDIA.match(first): left.append(json.dumps([m.name, m.size, m.mtime], ensure_ascii=False)); continue
                m.pax_headers = {}; dst.addfile(m, Joined(first, f)); kept[0] += 1; kept[1] += m.size
            note = '\n'.join(left).encode(); i = tarfile.TarInfo('_left_out.jsonl'); i.size = len(note); dst.addfile(i, io.BytesIO(note))
        whole = True
    except Exception as e: said = f'{type(e).__name__}: {e} '
    p.kill() if not whole else p.wait(); out.close()
    row = {'app': package, 'kept': kept, 'left_out': len(left), 'whole': whole, 'seconds': round(time.time() - t0, 1), 'at': time.strftime('%m-%d %H:%M:%S')}
    if whole: os.replace(part, target / (package + '.sealed'))
    else: part.unlink(); row['said'] = (said + shell(serial, 'cat /data/local/tmp/ad/err').strip())[-260:]
    with open(target / '_log.jsonl', 'a', encoding='utf-8') as f: f.write(json.dumps(row, ensure_ascii=False) + '\n')
    return row


class Joined:
    def __init__(self, first, rest): self.first, self.rest = first, rest
    def read(self, n=-1):
        if not self.first: return self.rest.read(n)
        b = self.first if n < 0 else self.first[:n]; self.first = self.first[len(b):]
        return b + (self.rest.read(-1 if n < 0 else n - len(b)) if n < 0 or n > len(b) else b'')


if __name__ == '__main__':
    sys.stdout.reconfigure(encoding='utf-8'); serial, target, *wanted = settings.arguments(); target = pathlib.Path(target); target.mkdir(parents=True, exist_ok=True)
    for package in wanted: print(json.dumps(export(serial, target, package), ensure_ascii=False), flush=True)
