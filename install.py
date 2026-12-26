#!/usr/bin/env python3
"""Universal installer for Q1 Pro Resonance Monitor (Linux / macOS / Windows).

Single-file, stdlib-only. Works both from a cloned repo and from a one-liner:

  Python 3 (any OS):
    python -c "import urllib.request,exec;exec(urllib.request.urlopen('https://raw.githubusercontent.com/Hapk0T/q1pro-resonance-monitor/refs/heads/main/install.py').read())"

  Linux / macOS:
    curl -fsSL https://raw.githubusercontent.com/Hapk0T/q1pro-resonance-monitor/refs/heads/main/install.sh | bash

  Windows PowerShell:
    irm https://raw.githubusercontent.com/Hapk0T/q1pro-resonance-monitor/refs/heads/main/install.ps1 | iex
"""

import argparse
import getpass
import json
import os
import shutil
import subprocess
import sys
import urllib.request

REPO = 'Hapk0T/q1pro-resonance-monitor'
BRANCH = 'main'
RAW = 'https://raw.githubusercontent.com/%s/refs/heads/%s/' % (REPO, BRANCH)
APP_FILE = 'resonance_monitor.py'
APP_NAME = 'q1pro-resonance-monitor'
WIN = os.name == 'nt'
SELF = globals().get('__file__', '') or 'install.py'


def default_dir():
    if WIN:
        return os.path.join(os.environ.get('LOCALAPPDATA',
                                           os.path.expanduser('~\\AppData\\Local')), APP_NAME)
    return os.path.expanduser('~/.local/share/' + APP_NAME)


def python_exe():
    return sys.executable


def pythonw_exe():
    if WIN and sys.executable.lower().endswith('python.exe'):
        w = sys.executable[:-9] + 'pythonw.exe'
        if os.path.isfile(w):
            return w
    return sys.executable


def _q(s):
    return ('"' + s.replace('"', '\\"') + '"') if WIN else ("'" + s.replace("'", "'\\''") + "'")


def run(cmd, check=False, capture=False):
    try:
        return subprocess.run(cmd, check=check,
                              stdout=subprocess.PIPE if capture else None,
                              stderr=subprocess.STDOUT if capture else None,
                              text=True)
    except OSError as e:
        print('  ! %s' % e)
        return None


def download(name, dest):
    url = RAW + name
    print('  downloading %s' % url)
    with urllib.request.urlopen(url, timeout=20) as r:
        data = r.read()
    with open(dest, 'wb') as f:
        f.write(data)


def local_source(name):
    here = os.path.dirname(os.path.abspath(SELF)) if SELF else ''
    cand = os.path.join(here, name) if here else ''
    return cand if cand and os.path.isfile(cand) else None


def norm_host(raw):
    s = str(raw).strip().rstrip('/')
    if not s.startswith('http://') and not s.startswith('https://'):
        s = 'http://' + s
    return s


Q1_HOSTKEY = 'ssh-ed25519 255 SHA256:Cq0Bc7Gnse+bXlYJwxby79AYWlaf5rZSQUu/6zOcIGg'


def make_ssh_command(host, user, password, hostkey=''):
    h = norm_host(host).replace('http://', '').replace('https://', '').split(':')[0]
    user = (user or 'root').strip()
    if WIN:
        plink = shutil.which('plink.exe') or r'C:\Users\danma\plink.exe'
        if os.path.isfile(plink):
            plink = os.path.abspath(plink)
        else:
            plink = 'plink.exe'
        cmd = '%s -ssh %s@%s -batch' % (_q(plink), user, h)
        if password:
            cmd += ' -pw ' + _q(password)
        if hostkey:
            cmd += ' -hostkey ' + _q(hostkey)
        return cmd + ' cat {path}'
    if password and shutil.which('sshpass'):
        return 'sshpass -p %s ssh -o StrictHostKeyChecking=accept-new %s@%s cat {path}' % (
            _q(password), user, h)
    return 'ssh -o BatchMode=yes -o StrictHostKeyChecking=accept-new %s@%s cat {path}' % (user, h)


def load_profiles(path):
    try:
        with open(path, 'r', encoding='utf-8') as f:
            d = json.load(f)
        if isinstance(d, dict) and isinstance(d.get('printers'), list):
            return d
    except Exception:
        pass
    return {'last': '', 'printers': []}


def save_profiles(data, path):
    with open(path, 'w', encoding='utf-8') as f:
        json.dump(data, f, indent=2, ensure_ascii=False)
    if not WIN:
        try:
            os.chmod(path, 0o600)
        except OSError:
            pass


def setup_autostart(inst_dir, pfile, port, enable=True):
    exe = pythonw_exe()
    app = os.path.join(inst_dir, APP_FILE)
    cmd = '%s %s --no-menu --profiles %s' % (_q(exe), _q(app), _q(pfile))
    if WIN:
        startup = os.path.join(os.environ['APPDATA'],
                               'Microsoft', 'Windows', 'Start Menu', 'Programs', 'Startup')
        os.makedirs(startup, exist_ok=True)
        bat = os.path.join(startup, APP_NAME + '.bat')
        if enable:
            with open(bat, 'w', encoding='utf-8') as f:
                f.write('@echo off\r\nstart "" %s\r\n' % cmd)
            print('  autostart: %s' % bat)
        elif os.path.isfile(bat):
            os.remove(bat)
            print('  autostart removed')
        with open(os.path.join(inst_dir, 'start.bat'), 'w', encoding='utf-8') as f:
            f.write('@echo off\r\nstart "" %s\r\necho http://localhost:%d\r\n' % (cmd, port))
        return
    unit_dir = os.path.expanduser('~/.config/systemd/user')
    unit = os.path.join(unit_dir, APP_NAME + '.service')
    if enable and shutil.which('systemctl') and os.path.isdir('/run/systemd/users'):
        os.makedirs(unit_dir, exist_ok=True)
        with open(unit, 'w', encoding='utf-8') as f:
            f.write('[Unit]\nDescription=Q1 Pro Resonance Monitor\n'
                    'After=network-online.target\nWants=network-online.target\n\n'
                    '[Service]\nType=simple\nExecStart=%s\nRestart=on-failure\n'
                    'RestartSec=3\n\n[Install]\nWantedBy=default.target\n' % cmd)
        print('  systemd user service: %s' % unit)
        run(['systemctl', '--user', 'daemon-reload'])
        run(['systemctl', '--user', 'enable', '--now', APP_NAME + '.service'])
        return
    adir = os.path.expanduser('~/.config/autostart')
    desktop = os.path.join(adir, APP_NAME + '.desktop')
    if enable:
        os.makedirs(adir, exist_ok=True)
        with open(desktop, 'w', encoding='utf-8') as f:
            f.write('[Desktop Entry]\nType=Application\nName=Q1 Pro Resonance Monitor\n'
                    'Exec=%s\nTerminal=false\nX-GNOME-Autostart-enabled=true\n' % cmd)
        print('  autostart: %s' % desktop)
    elif os.path.isfile(desktop):
        os.remove(desktop)


def stop_service():
    if WIN:
        return
    if shutil.which('systemctl'):
        run(['systemctl', '--user', 'stop', APP_NAME + '.service'])
    out = run(['ps', '-eo', 'pid=,args='], capture=True)
    if out and out.returncode == 0:
        for line in out.stdout.splitlines():
            if APP_FILE in line and 'install.py' not in line:
                pid = line.strip().split(None, 1)[0]
                if pid.isdigit() and int(pid) != os.getpid():
                    run(['kill', pid])


def do_uninstall(inst_dir):
    print('Uninstalling %s from %s' % (APP_NAME, inst_dir))
    stop_service()
    if WIN:
        bat = os.path.join(os.environ['APPDATA'],
                           'Microsoft', 'Windows', 'Start Menu', 'Programs', 'Startup',
                           APP_NAME + '.bat')
        if os.path.isfile(bat):
            os.remove(bat)
    else:
        for p in (os.path.expanduser('~/.config/systemd/user/' + APP_NAME + '.service'),
                  os.path.expanduser('~/.config/autostart/' + APP_NAME + '.desktop')):
            if os.path.isfile(p):
                os.remove(p)
        run(['systemctl', '--user', 'daemon-reload'])
    if os.path.isdir(inst_dir):
        shutil.rmtree(inst_dir)
        print('  removed %s' % inst_dir)
    print('Done.')


def main():
    ap = argparse.ArgumentParser(description='Install Q1 Pro Resonance Monitor')
    ap.add_argument('--printer', default='', help='pre-add printer IP/host non-interactively')
    ap.add_argument('--name', default='', help='profile name for --printer')
    ap.add_argument('--ssh-pass', default='', help='SSH password for --printer')
    ap.add_argument('--ssh-user', default='root')
    ap.add_argument('--ssh-hostkey', default='')
    ap.add_argument('--port', type=int, default=8089)
    ap.add_argument('--dir', default='', help='install directory')
    ap.add_argument('--no-service', action='store_true')
    ap.add_argument('--no-menu', action='store_true', help='skip interactive printer setup')
    ap.add_argument('--uninstall', action='store_true')
    ap.add_argument('--start', action='store_true')
    ap.add_argument('--stop', action='store_true')
    ap.add_argument('--status', action='store_true')
    args = ap.parse_args()

    inst_dir = os.path.abspath(args.dir or default_dir())
    app = os.path.join(inst_dir, APP_FILE)
    pfile = os.path.join(inst_dir, 'printers.json')
    cfg_path = os.path.join(inst_dir, 'config.json')

    if args.uninstall:
        do_uninstall(inst_dir)
        return
    if args.stop:
        stop_service()
        return
    if args.status:
        print('Install dir : %s' % inst_dir)
        print('App         : %s' % ('present' if os.path.isfile(app) else 'MISSING'))
        print('Profiles    : %s' % pfile)
        data = load_profiles(pfile)
        for i, p in enumerate(data['printers'], 1):
            print('  %d. %-22s %s%s' % (i, p.get('name'), p.get('host'),
                                        ' *' if p.get('name') == data.get('last') else ''))
        return

    os.makedirs(inst_dir, exist_ok=True)
    if local_source(APP_FILE):
        shutil.copy2(local_source(APP_FILE), app)
    else:
        download(APP_FILE, app)

    # Minimal non-secret settings
    cfg = {'port': args.port, 'bind': '0.0.0.0',
           'history': os.path.join(inst_dir, 'resonance_history.json'),
           'profiles': pfile}
    with open(cfg_path, 'w', encoding='utf-8') as f:
        json.dump(cfg, f, indent=2)

    # Non-interactive pre-add (for one-liners / CI)
    if args.printer:
        data = load_profiles(pfile)
        host = norm_host(args.printer)
        pw = args.ssh_pass
        if not pw and sys.stdin.isatty():
            try:
                pw = getpass.getpass('SSH password (Enter to skip): ')
            except (EOFError, KeyboardInterrupt):
                pw = ''
        elif not pw and not sys.stdin.isatty():
            pw = ''
        name = args.name or host.replace('http://', '')
        data['printers'] = [p for p in data['printers'] if p.get('name') != name]
        data['printers'].append({
            'name': name, 'host': host, 'ssh_user': args.ssh_user,
            'ssh_password': pw, 'port': args.port,
            'ssh_hostkey': args.ssh_hostkey,
            'ssh_command': make_ssh_command(host, args.ssh_user, pw, args.ssh_hostkey),
        })
        data['last'] = name
        save_profiles(data, pfile)
        print('  profile saved: %s (%s)' % (name, host))

    if not args.no_service:
        setup_autostart(inst_dir, pfile, args.port, True)

    # Interactive zapret-style menu on first / repeated launch
    if not args.no_menu and sys.stdin.isatty() and not args.start:
        env = os.environ.copy()
        env['Q1PR_CONFIG'] = cfg_path
        subprocess.call([python_exe(), app, '--menu', '--profiles', pfile], env=env)

    if args.start:
        stop_service()
        subprocess.Popen([python_exe(), app, '--no-menu', '--profiles', pfile],
                         creationflags=0x08000000 if WIN else 0)

    print('')
    print('Installed: %s' % inst_dir)
    print('Open:      http://localhost:%d' % args.port)
    print('Menu:      python "%s" --menu' % app)
    if os.path.isfile(SELF):
        print('Status:    python "%s" --status' % os.path.abspath(SELF))
        print('Uninstall: python "%s" --uninstall' % os.path.abspath(SELF))
    else:
        print('Uninstall: remove folder %s and its autostart entry' % inst_dir)


if __name__ == '__main__':
    main()
