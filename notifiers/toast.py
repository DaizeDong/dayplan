"""A notification on this computer's own screen (Windows). For a person who is at the desk.

config: title (optional), seconds (how long it stays, default 15).
"""
import os, subprocess

TITLE = '本机通知'
NEEDS = 'Windows'
HIDDEN = 0x08000000 if os.name == 'nt' else 0
SCRIPT = '''Add-Type -AssemblyName System.Windows.Forms; Add-Type -AssemblyName System.Drawing
$n = New-Object System.Windows.Forms.NotifyIcon; $n.Icon = [System.Drawing.SystemIcons]::Information; $n.Visible = $true
$t = [Console]::In.ReadToEnd(); $n.ShowBalloonTip(%d, $env:DAYPLAN_TITLE, $t, 'Info'); Start-Sleep -Seconds %d; $n.Dispose()'''


def send(text, cfg, ctx):
    if os.name != 'nt': raise RuntimeError('本机通知只在 Windows 上有')
    secs = int(cfg.get('seconds', 15))
    r = subprocess.run(['powershell', '-NoProfile', '-Command', SCRIPT % (secs * 1000, secs)], input=text[:250], text=True,
                       encoding='utf-8', capture_output=True, timeout=secs + 30, creationflags=HIDDEN,
                       env={**os.environ, 'DAYPLAN_TITLE': str(cfg.get('title', 'dayplan'))})
    if r.returncode: raise RuntimeError('本机通知没发出去：' + r.stderr.strip()[-160:])
