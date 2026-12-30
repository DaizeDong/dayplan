"""Find the phone, whatever way works now. usage: reach.py [--home <folder>] [--no-cable] prints the adb name.
1. the cable   2. Wi-Fi, at the address it had last   3. through a second phone on a cable (setting "helper"), which can reach it when
this computer cannot: some networks lose the computer's "who has this address" calls, so the phone is told to ping the computer
once, after which 2 works; if it still does not, the helper carries the connection itself.
Wireless debugging is lost when the phone restarts; it is switched on again the next time the cable is in."""
import pathlib, re, socket, subprocess, sys
sys.path.insert(0, str(pathlib.Path(__file__).parent))
import settings

PORT, RELAY = 5555, 15555


def adb(cfg, *args, timeout=20):
    try: p = subprocess.run([cfg['adb'], *args], capture_output=True, text=True, encoding='utf-8', errors='replace', stdin=subprocess.DEVNULL, timeout=timeout); return p.stdout if p.returncode == 0 else ''
    except subprocess.TimeoutExpired: return ''


def answers(cfg, name):
    """True when this name is up and is really the phone we mean, not whoever has its old address now."""
    return adb(cfg, '-s', name, 'get-state', timeout=8).strip() == 'device' and adb(cfg, '-s', name, 'shell', 'getprop', 'ro.serialno', timeout=8).strip() == cfg['serial']


def dial(cfg, address):
    if answers(cfg, address): return True
    adb(cfg, 'disconnect', address, timeout=8); adb(cfg, 'connect', address, timeout=12)
    return answers(cfg, address)


def memory(cfg): return pathlib.Path(cfg['state']).with_name('phone_address.txt')


def learn(cfg, dev):
    """Keep the phone's present Wi-Fi address, and see that wireless debugging is on."""
    found = re.search(r'inet (\d+(?:\.\d+){3})', adb(cfg, '-s', dev, 'shell', 'ip', '-4', 'addr', 'show', 'wlan0'))
    if found: memory(cfg).write_text(f'{found[1]}:{PORT}', 'utf-8')
    if dev == cfg['serial'] and adb(cfg, '-s', dev, 'shell', 'getprop', 'service.adb.tcp.port').strip() != str(PORT):
        adb(cfg, '-s', dev, 'tcpip', str(PORT)); adb(cfg, '-s', dev, 'wait-for-device', timeout=20)


def through_helper(cfg, address):
    helper = cfg.get('helper')
    if not helper or adb(cfg, '-s', helper, 'get-state', timeout=8).strip() != 'device': return None
    ip, port = address.split(':'); here = f'127.0.0.1:{RELAY}'
    listening = f'toybox nc -L -s 127.0.0.1 -p {RELAY} toybox nc {ip} {port}'
    adb(cfg, '-s', helper, 'shell', f"pkill -f 'nc -L -s 127.0.0.1 -p {RELAY}'"); adb(cfg, '-s', helper, 'shell', f'nohup {listening} >/dev/null 2>&1 &')
    adb(cfg, '-s', helper, 'forward', f'tcp:{RELAY}', f'tcp:{RELAY}')
    if not dial(cfg, here): return None
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s: s.connect((ip, 9)); me = s.getsockname()[0]
    adb(cfg, '-s', here, 'shell', 'ping', '-c', '3', '-W', '2', me)      # its question teaches this computer the way back
    if dial(cfg, address): adb(cfg, 'disconnect', here); adb(cfg, '-s', helper, 'shell', f"pkill -f 'nc -L -s 127.0.0.1 -p {RELAY}'"); return address
    return here


def device(cfg, cable=True):
    if cable and answers(cfg, cfg['serial']): learn(cfg, cfg['serial']); dial(cfg, memory(cfg).read_text('utf-8')) if memory(cfg).exists() else None; return cfg['serial']
    known = [memory(cfg).read_text('utf-8').strip()] if memory(cfg).exists() else []
    for address in dict.fromkeys(filter(None, known + [cfg.get('wifi')])):
        name = address if dial(cfg, address) else through_helper(cfg, address)
        if name: learn(cfg, name); return name
    return None


if __name__ == '__main__': print(device(settings.load(), '--no-cable' not in sys.argv))
