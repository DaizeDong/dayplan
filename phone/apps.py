"""Export the private data of the phone's apps through its own backup service: one encrypted file per app, nothing readable on disk.
usage: apps.py <serial> <target folder> <package>...
The phone picks the files before it sends them, because the service gives an app five minutes and Wi-Fi is slow. Pictures, films,
sound and program files stay there; their names and sizes are in _left_out.jsonl inside each export.
The service stops an app of the store while it is read and starts it again; built-in apps keep running. Results go to _log.jsonl."""
import hashlib, json, os, pathlib, re, subprocess, sys, time
sys.path.insert(0, str(pathlib.Path(__file__).parent))
import sealed, settings

ADB = settings.load()["adb"]
TOOL = pathlib.Path(__file__).with_name('appdata.zip')      # built from AppData.java, which says what these patterns do
LEAVE = (r'(?i)\.(jpe?g|png|webp|gif|heic|avif|bmp|mp4|mov|mkv|webm|flv|ts|m4s|mp3|m4a|flac|ogg|opus|wav|aac|so|apk|dex|odex|vdex|jar|ttf|otf|wasm|bundle|pag|lottie|svga|mnn|tflite|onnx|cnt|exo)$')
START = r'(?s)\xff\xd8\xff|\x89PNG|GIF8|RIFF....WEBP|....ftyp|wxgf|\x7fELF|dex\n|\x1a\x45\xdf\xa3|ID3|fLaC|OggS'


def shell(serial, command): return subprocess.run([ADB, '-s', serial, 'exec-out', command], capture_output=True, stdin=subprocess.DEVNULL, timeout=60).stdout.decode('utf-8', 'replace')


def ready(serial):
    """Put the small program on the phone when it is missing or another version."""
    if hashlib.md5(TOOL.read_bytes()).hexdigest() in shell(serial, 'mkdir -p /data/local/tmp/ad; md5sum /data/local/tmp/appdata.zip'): return
    subprocess.run([ADB, '-s', serial, 'push', str(TOOL), '/data/local/tmp/appdata.zip'], check=True, capture_output=True, stdin=subprocess.DEVNULL, timeout=60)


def export(serial, target, package, only=''):
    """With `only` just the files whose name fits this pattern."""
    ready(serial); t0, part, out = time.time(), target / (package + '.part'), None
    run = f"LEAVE='{LEAVE}' START='{START}' ONLY='{only}' CLASSPATH=/data/local/tmp/appdata.zip app_process / AppData {package} 2>/data/local/tmp/ad/err"
    p = subprocess.Popen([ADB, '-s', serial, 'exec-out', run], stdout=subprocess.PIPE, stdin=subprocess.DEVNULL, bufsize=1 << 20); out = sealed.Writer(part)
    while b := p.stdout.read(1 << 20): out.write(b)
    p.wait(); out.close(); said = shell(serial, 'cat /data/local/tmp/ad/err').strip(); ok = re.search(r'^ok (\d+) (\d+) (\d+)$', said, re.M)
    row = {'app': package, 'kept': [int(ok[2]), int(ok[1])] if ok else [0, 0], 'left_out': int(ok[3]) if ok else 0, 'whole': bool(ok), 'seconds': round(time.time() - t0, 1), 'at': time.strftime('%m-%d %H:%M:%S')}
    if ok: os.replace(part, target / (package + '.sealed'))
    else: part.unlink(); row['said'] = said[-260:] or 'the phone went away'
    with open(target / '_log.jsonl', 'a', encoding='utf-8') as f: f.write(json.dumps(row, ensure_ascii=False) + '\n')
    return row


if __name__ == '__main__':
    sys.stdout.reconfigure(encoding='utf-8'); serial, target, *wanted = settings.arguments(); target = pathlib.Path(target); target.mkdir(parents=True, exist_ok=True)
    for package in wanted: print(json.dumps(export(serial, target, package), ensure_ascii=False), flush=True)
