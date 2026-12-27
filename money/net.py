"""HTTPS for the pulled sources: straight out, or through an SSH tunnel to a machine elsewhere.

Some exchanges refuse requests from some countries. With `via` set to an SSH host, the TLS connection is carried
through `ssh -L` to that host and on to the exchange. The tunnel sees only encrypted bytes: the keys stay here.
"""
import atexit, http.client, json, socket, ssl, subprocess, time

UA = 'dayplan-money/1'
_tunnels = {}      # (via, host) -> (process, local port)


def _free_port():
    with socket.socket() as s:
        s.bind(('127.0.0.1', 0)); return s.getsockname()[1]


def _tunnel(via, host):
    key = (via, host)
    if key in _tunnels and _tunnels[key][0].poll() is None: return _tunnels[key][1]
    port = _free_port()
    p = subprocess.Popen(['ssh', '-N', '-o', 'BatchMode=yes', '-o', 'ExitOnForwardFailure=yes', '-L', f'127.0.0.1:{port}:{host}:443', via],
                         stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    for _ in range(100):
        if p.poll() is not None: raise OSError(f'通往 {via} 的通道没建起来')
        try:
            socket.create_connection(('127.0.0.1', port), timeout=0.2).close(); break
        except OSError: time.sleep(0.1)
    else:
        p.kill(); raise OSError(f'通往 {via} 的通道没建起来')
    _tunnels[key] = (p, port); return port


@atexit.register
def close():
    for p, _ in _tunnels.values(): p.kill()
    _tunnels.clear()


class _Through(http.client.HTTPSConnection):
    """TLS to `host`, carried over a local port. The certificate is still checked against `host`."""
    def __init__(self, host, port, **kw):
        super().__init__(host, timeout=40, context=ssl.create_default_context(), **kw); self._local = port

    def connect(self):
        self.sock = self._context.wrap_socket(socket.create_connection(('127.0.0.1', self._local), timeout=self.timeout), server_hostname=self.host)


def send(method, host, path, headers=None, body=None, via=None):
    """(status, parsed JSON or text). `path` includes the query. Never raises on an HTTP error status."""
    c = _Through(host, _tunnel(via, host)) if via else http.client.HTTPSConnection(host, timeout=40, context=ssl.create_default_context())
    try:
        data = body.encode() if isinstance(body, str) else body
        c.request(method, path, body=data, headers={'User-Agent': UA, 'Accept': 'application/json', **(headers or {})})
        r = c.getresponse(); raw = r.read().decode('utf-8', 'replace')
        try: return r.status, json.loads(raw)
        except ValueError: return r.status, raw
    finally: c.close()
