#!/usr/bin/env python3
"""Установщик, обновление и удаление монитора резонанса Q1 Pro.

Работает на Windows, Linux и macOS — только стандартная библиотека Python 3.

  Windows:  двойной клик по install.bat
  Linux:    curl -fsSL https://raw.githubusercontent.com/Hapk0T/q1pro-resonance-monitor/refs/heads/main/install.sh?v=2.0.0 | bash
  Любая ОС: python -c "import urllib.request,exec;exec(urllib.request.urlopen('https://raw.githubusercontent.com/Hapk0T/q1pro-resonance-monitor/refs/heads/main/install.py?v=2.0.0').read())"

При установке и обновлении:
  - находит и обновляет прежние копии программы;
  - сохраняет профили принтеров и историю замеров;
  - убирает устаревшие файлы, записи автозапуска и временные папки;
  - никогда не трогает сам Python и другие программы.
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
VERSION = '2.0.0'
RAW = 'https://raw.githubusercontent.com/%s/refs/heads/%s/' % (REPO, BRANCH)
APP_FILE = 'resonance_monitor.py'
APP_NAME = 'q1pro-resonance-monitor'
WIN = os.name == 'nt'
SELF = globals().get('__file__', '') or 'install.py'
DATA_FILES = ('printers.json', 'config.json', 'resonance_history.json')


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


def quote_arg(value):
    return ('"' + value.replace('"', '\\"') + '"') if WIN else ("'" + value.replace("'", "'\\''") + "'")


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
    url = RAW + name + '?v=' + VERSION
    print('  downloading %s' % url)
    with urllib.request.urlopen(url, timeout=20) as r:
        data = r.read()
    with open(dest, 'wb') as f:
        f.write(data)


def local_source(name):
    here = os.path.dirname(os.path.abspath(SELF)) if SELF else ''
    cand = os.path.join(here, name) if here else ''
    return cand if cand and os.path.isfile(cand) else None


def normalize_host(raw):
    """Привести адрес принтера к виду http://host."""
    value = str(raw).strip().rstrip('/')
    if not value.startswith('http://') and not value.startswith('https://'):
        value = 'http://' + value
    return value


Q1_DEFAULT_HOSTKEY = 'ssh-ed25519 255 SHA256:Cq0Bc7Gnse+bXlYJwxby79AYWlaf5rZSQUu/6zOcIGg'


def make_ssh_command(host, user, password, hostkey=''):
    h = normalize_host(host).replace('http://', '').replace('https://', '').split(':')[0]
    user = (user or 'root').strip()
    if WIN:
        candidates = [
            shutil.which('plink.exe'),
            shutil.which('plink'),
            os.path.join(os.environ.get('LOCALAPPDATA', ''), APP_NAME, 'plink.exe'),
            os.path.join(os.environ.get('PROGRAMFILES', r'C:\Program Files'), 'PuTTY', 'plink.exe'),
            os.path.join(os.environ.get('PROGRAMFILES(X86)', r'C:\Program Files (x86)'), 'PuTTY', 'plink.exe'),
            os.path.join(os.path.expanduser('~'), 'Downloads', 'plink.exe'),
            os.path.join(os.path.expanduser('~'), 'plink.exe'),
        ]
        plink = next((p for p in candidates
                      if p and os.path.isabs(p) and os.path.isfile(p)), 'plink.exe')
        if os.path.isabs(plink):
            plink = os.path.abspath(plink)
        cmd = '%s -ssh %s@%s -batch' % (quote_arg(plink), user, h)
        if password:
            cmd += ' -pw ' + quote_arg(password)
        if hostkey:
            cmd += ' -hostkey ' + quote_arg(hostkey)
        return cmd + ' cat {path}'
    if password and shutil.which('sshpass'):
        return 'sshpass -p %s ssh -o StrictHostKeyChecking=accept-new %s@%s cat {path}' % (
            quote_arg(password), user, h)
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


def known_locations():
    """Places where older versions of this program might live."""
    home = os.path.expanduser('~')
    dirs = [default_dir()]
    if WIN:
        dirs += [
            os.path.join(os.environ.get('APPDATA', ''), APP_NAME),
            os.path.join(home, 'Downloads', APP_NAME),
            os.path.join(home, APP_NAME),
        ]
    else:
        dirs += [
            os.path.join(home, '.local', 'share', APP_NAME),
            os.path.join(home, '.config', APP_NAME),
            os.path.join(home, APP_NAME),
        ]
    seen, out = set(), []
    for d in dirs:
        if not d:
            continue
        p = os.path.abspath(d)
        if p not in seen:
            seen.add(p)
            out.append(p)
    return out


def autostart_paths():
    if WIN:
        return [os.path.join(os.environ.get('APPDATA', ''),
                             'Microsoft', 'Windows', 'Start Menu', 'Programs', 'Startup',
                             APP_NAME + '.bat')]
    return [os.path.expanduser('~/.config/systemd/user/' + APP_NAME + '.service'),
            os.path.expanduser('~/.config/autostart/' + APP_NAME + '.desktop')]


def is_ours(path):
    """True if directory contains our app or data files (and is not a git checkout)."""
    if not os.path.isdir(path):
        return False
    if os.path.isdir(os.path.join(path, '.git')):
        return False
    names = set(os.listdir(path))
    return APP_FILE in names or any(f in names for f in DATA_FILES)


def stop_running():
    """Stop ONLY processes running resonance_monitor.py, never touch other Python processes."""
    if WIN:
        try:
            out = subprocess.run(
                ['powershell', '-NoProfile', '-Command',
                 "Get-CimInstance Win32_Process -Filter \"Name='python.exe' OR Name='pythonw.exe'\" "
                 "| Where-Object { $_.CommandLine -like '*resonance_monitor.py*' } "
                 "| ForEach-Object { $_.ProcessId }"],
                capture_output=True, text=True, timeout=15)
            for pid in out.stdout.split():
                if pid.strip().isdigit() and int(pid) != os.getpid():
                    run(['taskkill', '/PID', pid.strip(), '/F'])
                    print('  stopped old process %s' % pid.strip())
        except Exception:
            pass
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
                    print('  stopped old process %s' % pid)


def remove_autostart():
    for p in autostart_paths():
        if os.path.isfile(p):
            try:
                os.remove(p)
                print('  removed autostart: %s' % p)
            except OSError:
                pass
    if not WIN and shutil.which('systemctl'):
        run(['systemctl', '--user', 'daemon-reload'])


def cleanup_legacy(inst_dir, preserve_data=True):
    """Find old copies, migrate user data, remove stale files and autostart entries."""
    inst_dir = os.path.abspath(inst_dir)
    this_dir = os.path.dirname(os.path.abspath(SELF)) if SELF else ''
    stop_running()
    remove_autostart()

    for old in known_locations():
        if old == inst_dir or not is_ours(old):
            continue
        # never delete the directory the installer is currently running from
        if this_dir and os.path.normcase(old) == os.path.normcase(os.path.abspath(this_dir)):
            continue
        if preserve_data:
            os.makedirs(inst_dir, exist_ok=True)
            for name in DATA_FILES:
                src = os.path.join(old, name)
                dst = os.path.join(inst_dir, name)
                if not os.path.isfile(src):
                    continue
                if not os.path.isfile(dst):
                    shutil.copy2(src, dst)
                    print('  migrated %s from %s' % (name, os.path.basename(old)))
                elif name == 'printers.json':
                    # Сливаем профили по имени, чтобы не потерять принтеры из старой копии
                    try:
                        a = json.load(open(dst, encoding='utf-8'))
                        b = json.load(open(src, encoding='utf-8'))
                        known = {p.get('name') for p in a.get('printers', [])}
                        added = [p for p in b.get('printers', []) if p.get('name') not in known]
                        if added:
                            a.setdefault('printers', []).extend(added)
                            with open(dst, 'w', encoding='utf-8') as f:
                                json.dump(a, f, indent=2, ensure_ascii=False)
                            print('  merged %d profile(s) from %s' % (len(added), os.path.basename(old)))
                    except Exception:
                        pass
                elif name == 'resonance_history.json':
                    # Сливаем историю замеров по sig
                    try:
                        a = json.load(open(dst, encoding='utf-8'))
                        b = json.load(open(src, encoding='utf-8'))
                        if isinstance(a, list) and isinstance(b, list):
                            known = {h.get('sig') for h in a}
                            added = [h for h in b if h.get('sig') not in known]
                            if added:
                                a.extend(added)
                                a.sort(key=lambda h: h.get('t', 0))
                                with open(dst, 'w', encoding='utf-8') as f:
                                    json.dump(a[-150:], f)
                                print('  merged %d history record(s) from %s' % (len(added), os.path.basename(old)))
                    except Exception:
                        pass
        try:
            shutil.rmtree(old)
            print('  removed old copy: %s' % old)
        except OSError as e:
            print('  ! could not remove %s: %s' % (old, e))

    # clean leftover temp folders created by install.bat / install.ps1 / install.sh
    tmp = os.environ.get('TEMP') or '/tmp'
    for name in ('q1pr_install', 'q1pr_ps1_test'):
        p = os.path.join(tmp, name)
        if os.path.isdir(p) and (not this_dir or
                                 os.path.normcase(p) != os.path.normcase(os.path.abspath(this_dir))):
            try:
                shutil.rmtree(p)
            except OSError:
                pass  # may be in use by this very installer on Windows

    # clean leftover old config in home
    if not WIN:
        old_cfg = os.path.expanduser('~/.q1pro_resonance_monitor.json')
        if os.path.isfile(old_cfg):
            try:
                os.remove(old_cfg)
                print('  removed stale config: %s' % old_cfg)
            except OSError:
                pass


def setup_autostart(inst_dir, pfile, port, enable=True):
    exe = pythonw_exe()
    app = os.path.join(inst_dir, APP_FILE)
    cmd = '%s %s --no-menu --profiles %s' % (quote_arg(exe), quote_arg(app), quote_arg(pfile))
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


def do_uninstall(inst_dir, remove_all=True):
    print('Удаление %s...' % APP_NAME)
    stop_running()
    if remove_all:
        cleanup_legacy(inst_dir, preserve_data=False)
    else:
        remove_autostart()
    if os.path.isdir(inst_dir):
        shutil.rmtree(inst_dir)
        print('  удалено: %s' % inst_dir)
    print('Готово. Python и другие программы не затронуты.')


def main():
    ap = argparse.ArgumentParser(description='Install / update / remove Q1 Pro Resonance Monitor')
    ap.add_argument('--printer', default='', help='pre-add printer IP/host non-interactively')
    ap.add_argument('--name', default='', help='profile name for --printer')
    ap.add_argument('--ssh-pass', default='', help='SSH password for --printer')
    ap.add_argument('--ssh-user', default='root')
    ap.add_argument('--ssh-hostkey', default='')
    ap.add_argument('--port', type=int, default=8089)
    ap.add_argument('--dir', default='', help='install directory')
    ap.add_argument('--no-service', action='store_true')
    ap.add_argument('--no-menu', action='store_true')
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
        do_uninstall(inst_dir, remove_all=not args.dir)
        return
    if args.stop:
        stop_running()
        return
    if args.status:
        print('Version     : %s' % VERSION)
        print('Install dir : %s' % inst_dir)
        print('App         : %s' % ('present' if os.path.isfile(app) else 'MISSING'))
        print('Profiles    : %s' % pfile)
        data = load_profiles(pfile)
        for i, p in enumerate(data['printers'], 1):
            print('  %d. %-22s %s%s' % (i, p.get('name'), p.get('host'),
                                        ' *' if p.get('name') == data.get('last') else ''))
        return

    os.makedirs(inst_dir, exist_ok=True)
    # Update: stop old process, migrate data, remove stale copies, then write fresh files
    cleanup_legacy(inst_dir, preserve_data=True)

    if local_source(APP_FILE):
        shutil.copy2(local_source(APP_FILE), app)
    else:
        download(APP_FILE, app)

    # preserve custom port from existing config unless explicitly overridden
    existing_cfg = {}
    if os.path.isfile(cfg_path):
        try:
            with open(cfg_path, 'r', encoding='utf-8') as f:
                existing_cfg = json.load(f)
        except Exception:
            existing_cfg = {}
    port = args.port if args.port != 8089 else existing_cfg.get('port', args.port)
    cfg = {'port': port, 'bind': existing_cfg.get('bind', '0.0.0.0'),
           'history': os.path.join(inst_dir, 'resonance_history.json'),
           'profiles': pfile, 'version': VERSION}
    with open(cfg_path, 'w', encoding='utf-8') as f:
        json.dump(cfg, f, indent=2)

    # Non-interactive pre-add (for one-liners / CI)
    if args.printer:
        data = load_profiles(pfile)
        host = normalize_host(args.printer)
        pw = args.ssh_pass or 'makerbase'
        name = args.name or host.replace('http://', '')
        data['printers'] = [p for p in data['printers'] if p.get('name') != name]
        hk = args.ssh_hostkey or (Q1_DEFAULT_HOSTKEY if '192.168.0.16' in host else '')
        cmd = make_ssh_command(host, args.ssh_user, pw, hk)
        # Если plink не нашёлся в типичных местах, но лежит рядом с установщиком — копируем
        if WIN and 'plink.exe' == cmd.split(' -ssh')[0].strip('"'):
            local_plink = os.path.join(os.path.dirname(os.path.abspath(SELF)), 'plink.exe')
            if os.path.isfile(local_plink):
                copied = os.path.join(inst_dir, 'plink.exe')
                if not os.path.isfile(copied):
                    shutil.copy2(local_plink, copied)
                cmd = cmd.replace('"plink.exe"', '"%s"' % copied, 1)
        data['printers'].append({
            'name': name, 'host': host, 'ssh_user': args.ssh_user,
            'ssh_password': pw, 'port': port,
            'ssh_hostkey': hk,
            'ssh_command': cmd,
        })
        data['last'] = name
        save_profiles(data, pfile)
        print('  profile saved: %s (%s)' % (name, host))

    if not args.no_service:
        setup_autostart(inst_dir, pfile, port, True)

    # Interactive printer selection menu on first / repeated launch
    if not args.no_menu and sys.stdin.isatty() and not args.start:
        env = os.environ.copy()
        env['Q1PR_CONFIG'] = cfg_path
        subprocess.call([python_exe(), app, '--menu', '--profiles', pfile], env=env)

    if args.start:
        stop_running()
        subprocess.Popen([python_exe(), app, '--no-menu', '--profiles', pfile],
                         creationflags=0x08000000 if WIN else 0)

    print('')
    print('Установлено (v%s): %s' % (VERSION, inst_dir))
    print('Открыть:   http://localhost:%d' % port)
    print('Меню:      python "%s" --menu' % app)
    if os.path.isfile(SELF):
        print('Статус:    python "%s" --status' % os.path.abspath(SELF))
        print('Удаление:  python "%s" --uninstall' % os.path.abspath(SELF))
    else:
        print('Удаление:  скачайте install.py и запустите: python install.py --uninstall')


if __name__ == '__main__':
    main()
