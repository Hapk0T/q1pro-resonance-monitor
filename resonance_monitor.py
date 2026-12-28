#!/usr/bin/env python3
"""Монитор калибровки резонанса для Qidi Q1 Pro (и любого принтера с Klipper + Moonraker).

Запускается на компьютере, а не на принтере. Читает данные через веб-API Moonraker
и показывает в браузере графики резонанса, активные шейперы и историю замеров —
это удобно при подтяжке ремней CoreXY.

На принтер ничего не устанавливается и не записывается.
Документация: https://github.com/Hapk0T/q1pro-resonance-monitor
"""

import argparse
import getpass
import glob
import json
import os
import re
import shlex
import shutil
import subprocess
import sys
import threading
import time
import urllib.request
import urllib.parse
import webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
WIN = os.name == 'nt'
PROFILES_PATH = os.environ.get('Q1PR_PROFILES', '') or os.path.join(SCRIPT_DIR, 'printers.json')


def quote_arg(value):
    """Экранировать один аргумент для командной строки текущей ОС."""
    if WIN:
        return '"' + value.replace('"', '\\"') + '"'
    return "'" + value.replace("'", "'\\''") + "'"


def normalize_host(value):
    """Привести адрес принтера к виду http://host (без порта Moonraker)."""
    host = str(value).strip().rstrip('/')
    if not host.startswith('http://') and not host.startswith('https://'):
        host = 'http://' + host
    return re.sub(r':7125$', '', host)


# Известный отпечаток SSH-ключа для стандартной прошивки Qidi Q1 Pro.
# Подставляется по умолчанию при добавлении принтера 192.168.0.16 — это избавляет
# от запроса «Are you sure you want to continue connecting» при каждом запуске.
Q1_DEFAULT_HOSTKEY = 'ssh-ed25519 255 SHA256:Cq0Bc7Gnse+bXlYJwxby79AYWlaf5rZSQUu/6zOcIGg'


def make_ssh_command(host, user, password, hostkey=''):
    """Собрать команду чтения файла с принтера. Вместо {path} подставляется путь к CSV.

    Свежие calibration_data_*.csv Klipper пишет в /tmp принтера, а Moonraker
    отдаёт только printer_data/logs. SSH нужен только для того, чтобы забрать
    эти свежие файлы и нарисовать по ним график PSD.
    """
    addr = re.sub(r'^https?://', '', normalize_host(host)).split(':')[0]
    user = (user or 'root').strip()
    if WIN:
        # PuTTY plink: ищем в PATH, в папке программы, в стандартной папке PuTTY
        # и рядом с пользовательскими загрузками (часто кладут именно туда).
        candidates = [
            shutil.which('plink.exe'),
            shutil.which('plink'),
            os.path.join(SCRIPT_DIR, 'plink.exe'),
            os.path.join(os.environ.get('PROGRAMFILES', r'C:\Program Files'), 'PuTTY', 'plink.exe'),
            os.path.join(os.environ.get('PROGRAMFILES(X86)', r'C:\Program Files (x86)'), 'PuTTY', 'plink.exe'),
            os.path.join(os.path.expanduser('~'), 'Downloads', 'plink.exe'),
            os.path.join(os.path.expanduser('~'), 'plink.exe'),
        ]
        plink = next((p for p in candidates
                      if p and os.path.isabs(p) and os.path.isfile(p)), 'plink.exe')
        if os.path.isabs(plink):
            plink = os.path.abspath(plink)
        cmd = '%s -ssh %s@%s -batch' % (quote_arg(plink), user, addr)
        if password:
            cmd += ' -pw ' + quote_arg(password)
        if hostkey:
            cmd += ' -hostkey ' + quote_arg(hostkey)
        return cmd + ' cat {path}'
    if password and shutil.which('sshpass'):
        return 'sshpass -p %s ssh -o StrictHostKeyChecking=accept-new %s@%s cat {path}' % (
            quote_arg(password), user, addr)
    return 'ssh -o BatchMode=yes -o StrictHostKeyChecking=accept-new %s@%s cat {path}' % (user, addr)


def load_profiles(path=PROFILES_PATH):
    try:
        with open(path, 'r', encoding='utf-8') as f:
            d = json.load(f)
        if isinstance(d, dict) and isinstance(d.get('printers'), list):
            return d
    except Exception:
        pass
    return {'last': '', 'printers': []}


def save_profiles(data, path=PROFILES_PATH):
    with open(path, 'w', encoding='utf-8') as f:
        json.dump(data, f, indent=2, ensure_ascii=False)
    if not WIN:
        try:
            os.chmod(path, 0o600)
        except OSError:
            pass


def ask(text, default=''):
    try:
        v = input(text + (' [%s]' % default if default else '') + ': ').strip()
    except (EOFError, KeyboardInterrupt):
        return default
    return v or default


def ask_password(text):
    if sys.stdin.isatty():
        try:
            return getpass.getpass(text)
        except (EOFError, KeyboardInterrupt):
            return ''
    return ask(text)


def add_printer(data, path=PROFILES_PATH):
    print('\n  === Добавление принтера ===')
    print('  IP-адрес можно посмотреть на экране принтера в разделе Сеть / Wi-Fi')
    host = normalize_host(ask('  Адрес принтера (IP или имя)', '192.168.0.16'))
    name = ask('  Название профиля', host.replace('http://', ''))
    user = ask('  SSH-пользователь', 'root')
    typed_pw = ask_password('  SSH-пароль (Enter — стандартный makerbase)')
    password = typed_pw or 'makerbase'
    default_key = Q1_DEFAULT_HOSTKEY if '192.168.0.16' in host else ''
    hk = ask('  Отпечаток SSH-ключа (Enter — пропустить)', default_key) if WIN else ''
    port = ask('  Порт веб-страницы на этом ПК', '8089')
    try:
        port = int(port)
    except ValueError:
        port = 8089
    prof = {
        'name': name, 'host': host, 'ssh_user': user,
        'ssh_password': password, 'ssh_hostkey': hk, 'port': port,
        'ssh_command': make_ssh_command(host, user, password, hk),
    }
    data['printers'].append(prof)
    data['last'] = name
    save_profiles(data, path)
    print('  Сохранено: %s (%s)' % (name, host))
    return prof


def profile_menu(path=PROFILES_PATH):
    """Нумерованное меню сохранённых принтеров."""
    while True:
        data = load_profiles(path)
        printers = data['printers']
        print('\n  Q1 Pro Resonance Monitor — выбор принтера')
        print('  -------------------------------------------')
        if not printers:
            print('  Сохранённых принтеров пока нет.')
            return add_printer(data, path)
        for i, p in enumerate(printers, 1):
            mark = ' *' if p.get('name') == data.get('last') else ''
            print('  %d. %-22s %s%s' % (i, p.get('name', '?'), p.get('host', '?'), mark))
        print('  -------------------------------------------')
        print('  A. Добавить    E. Пароль    D. Удалить    0. Выход')
        last_name = data.get('last')
        default_idx = 1
        for i, p in enumerate(printers, 1):
            if p.get('name') == last_name:
                default_idx = i
                break
        choice = ask('  Выберите пункт (1-%d, по умолчанию %d)' % (len(printers), default_idx),
                     str(default_idx))
        c = choice.lower()
        if c == '0':
            sys.exit(0)
        if c in ('a', 'add', '+', 'n', 'д'):
            add_printer(data, path)
            continue
        if c in ('d', 'del', 'delete', 'у'):
            idx = ask('  Номер для удаления', '')
            if idx.isdigit() and 1 <= int(idx) <= len(printers):
                removed = printers.pop(int(idx) - 1)
                if data.get('last') == removed.get('name'):
                    data['last'] = printers[-1]['name'] if printers else ''
                save_profiles(data, path)
                print('  Удалено: %s' % removed.get('name'))
            continue
        if c in ('e', 'edit', 'p', 'password', 'п'):
            idx = ask('  Номер профиля', '1')
            if idx.isdigit() and 1 <= int(idx) <= len(printers):
                p = printers[int(idx) - 1]
                if sys.stdin.isatty():
                    try:
                        pw = getpass.getpass('  Новый SSH-пароль (Enter — очистить): ')
                    except (EOFError, KeyboardInterrupt):
                        pw = None
                else:
                    pw = ask('  Новый SSH-пароль (Enter — очистить)')
                if pw is not None:
                    p['ssh_password'] = pw
                    p['ssh_command'] = make_ssh_command(p['host'], p.get('ssh_user', 'root'), pw,
                                                        p.get('ssh_hostkey', ''))
                    save_profiles(data, path)
                    print('  Обновлено: %s' % p.get('name'))
            continue
        if c.isdigit() and 1 <= int(c) <= len(printers):
            p = printers[int(c) - 1]
            data['last'] = p.get('name', '')
            save_profiles(data, path)
            return p
        print('  Неверный выбор')


def load_config():
    ap = argparse.ArgumentParser(description='Q1 Pro resonance monitor')
    ap.add_argument('--config', default=os.environ.get('Q1PR_CONFIG', ''), help='path to config.json')
    ap.add_argument('--profiles', default=PROFILES_PATH, help='path to printers.json')
    ap.add_argument('--printer', default='', help='printer host/IP (non-interactive)')
    ap.add_argument('--profile', default='', help='saved printer name (non-interactive)')
    ap.add_argument('--port', type=int, default=0, help='override local web port')
    ap.add_argument('--bind', default='', help='override bind address')
    ap.add_argument('--history', default='', help='history JSON path')
    ap.add_argument('--ssh-command', default='', help='override SSH command template with {path}')
    ap.add_argument('--menu', action='store_true', help='show printer selection menu')
    ap.add_argument('--no-menu', action='store_true', help='never show interactive menu')
    args = ap.parse_args()

    pfile = args.profiles
    cfg = {}
    cpath = args.config
    if not cpath:
        for cand in (os.path.join(SCRIPT_DIR, 'config.json'),
                     os.path.expanduser('~/.q1pro_resonance_monitor.json')):
            if os.path.isfile(cand):
                cpath = cand
                break
    if cpath and os.path.isfile(cpath):
        try:
            with open(cpath, 'r', encoding='utf-8') as f:
                cfg = json.load(f)
        except Exception as e:
            print('Warning: could not read config %s: %s' % (cpath, e), flush=True)

    interactive = (not args.no_menu and not args.printer and not args.profile
                   and not cpath and not os.environ.get('Q1PR_PRINTER')
                   and sys.stdin.isatty()) or args.menu
    prof = None
    if interactive:
        prof = profile_menu(pfile)
    elif args.profile or (not args.printer and os.path.isfile(pfile)):
        data = load_profiles(pfile)
        want = args.profile or data.get('last')
        for p in data['printers']:
            if p.get('name') == want:
                prof = p
                break

    host = normalize_host(args.printer or (prof or {}).get('host') or
                     cfg.get('printer') or os.environ.get('Q1PR_PRINTER', '192.168.0.16'))
    ssh_cmd = (args.ssh_command or (prof or {}).get('ssh_command') or
               cfg.get('ssh_command') or os.environ.get('Q1PR_SSH_COMMAND', ''))
    port = args.port or (prof or {}).get('port') or cfg.get('port') or int(os.environ.get('Q1PR_PORT', '8089'))
    bind = args.bind or cfg.get('bind') or os.environ.get('Q1PR_BIND', '0.0.0.0')
    hist = args.history or cfg.get('history') or os.path.join(SCRIPT_DIR, 'resonance_history.json')
    mr_port = cfg.get('moonraker_port', 7125)
    if args.printer and ':' in host.split('/')[-1] and not host.startswith('http://'):
        pass

    return {
        'printer': host,
        'moonraker': host + ':' + str(mr_port),
        'port': int(port),
        'bind': bind,
        'history': hist,
        'ssh_command': ssh_cmd,
        'profile': (prof or {}).get('name', ''),
        'config_path': cpath or pfile,
    }


CFG = load_config()
PRINTER = CFG['moonraker']
PORT = CFG['port']
BIND = CFG['bind']
HIST = CFG['history']
SSH_COMMAND = CFG['ssh_command']

RE_REC = re.compile(r'Recommended shaper_type_([xy]) = (\w+), shaper_freq_\1 = ([\d.]+) Hz')
RE_FIT = re.compile(r"Fitted shaper '([^']+)' frequency = ([\d.]+) Hz \(vibrations = ([\d.]+)%, smoothing ~= ([\d.]+)\)")
RE_CSV = re.compile(r'Shaper calibration data written to (\S+\.csv)')
RE_AXIS_START = re.compile(r'Calculating the best input shaper parameters for ([xy]) axis')
RE_SAVE = re.compile(r'save_config: set \[input_shaper\] (\w+) = (\S+)')
RE_LIVE = re.compile(r'shaper_type_([xy]):(\w+)\s+shaper_freq_\1:([\d.]+)')
RE_ACCEL = re.compile(r"To avoid too much smoothing with '([^']+)', suggested max_accel <= (\d+)")
RE_SHAPER_COL = re.compile(r'^(\w+)\(([\d.]+)\)$')
RE_CSV_AXIS = re.compile(r'calibration_data_([xy])(?:_|\.csv)')
RE_SAFE_PATH = re.compile(r'^/[A-Za-z0-9_./-]+\.csv$')

_lock = threading.Lock()
_cache = {}          # (url, ttl) -> (timestamp, text)
_csv_cache = {}      # remote path -> (mtime, parsed)
_fallback = {'ts': 0, 'lg': None}
_history_log = {'ts': 0, 'lg': None}
_ttl = 1.4


def http_get(path, extra_headers=None, timeout=2.0, ttl=None):
    url = PRINTER + path
    key = (url, ttl)
    now = time.time()
    with _lock:
        hit = _cache.get(key)
        if hit and now - hit[0] < (_ttl if ttl is None else ttl):
            return hit[1]
    req = urllib.request.Request(url, headers=extra_headers or {})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        data = r.read().decode('utf-8', errors='replace')
    with _lock:
        _cache[key] = (now, data)
    return data


def http_get_json(path, timeout=2.0):
    return json.loads(http_get(path, timeout=timeout))


def fetch_log_tail(nbytes=262144, ttl=None):
    try:
        return http_get('/server/files/logs/klippy.log',
                        {'Range': 'bytes=-%d' % nbytes}, timeout=4.0, ttl=ttl)
    except Exception:
        return ''


def fetch_remote_csv(remote_path):
    """CSV from printer logs via Moonraker, or from /tmp via optional SSH."""
    if not RE_SAFE_PATH.match(remote_path):
        return None
    now = time.time()
    hit = _csv_cache.get(remote_path)
    if hit and now - hit[0] < 60.0:
        return hit[1]
    text = None
    if remote_path.startswith('/home/mks/printer_data/logs/'):
        name = remote_path.rsplit('/', 1)[1]
        try:
            text = http_get('/server/files/logs/' + name, timeout=2.0)
        except Exception:
            pass
    elif remote_path.startswith('/tmp/') and SSH_COMMAND and '{path}' in SSH_COMMAND:
        try:
            cmd = SSH_COMMAND.replace('{path}', remote_path)
            argv = shlex.split(cmd, posix=(os.name != 'nt'))
            if WIN:
                # shlex с posix=False оставляет кавычки внутри токенов — снимаем их,
                # иначе CreateProcess не найдёт plink.exe по пути в кавычках
                argv = [a[1:-1] if len(a) >= 2 and a[0] == '"' and a[-1] == '"' else a
                        for a in argv]
            out = subprocess.run(argv, capture_output=True, timeout=8)
            if out.returncode == 0:
                text = out.stdout.decode('utf-8', errors='replace')
        except Exception:
            pass
    if text:
        with _lock:
            _csv_cache[remote_path] = (now, text)
    return text


def parse_sections(text):
    out = {}
    cur = None
    for raw in text.splitlines():
        s = raw.strip()
        if not s or s.startswith('#'):
            continue
        if s.startswith('[') and s.endswith(']'):
            cur = s
            out.setdefault(cur, {})
            continue
        if cur and ('=' in s or ':' in s):
            k, v = re.split(r'[=:]', s, maxsplit=1)
            out[cur][k.strip().lower()] = v.strip()
    return out


def read_config():
    try:
        text = http_get('/server/files/config/printer.cfg', timeout=2.0)
        head, marker, tail = text.partition('#*# <')
        active = parse_sections(head)
        saved = parse_sections(re.sub(r'^#\*#\s?', '', tail, flags=re.M)) if marker else {}
        skew = {}
        for name, opts in saved.items():
            if name.startswith('[skew_correction ') and 'xy_skew' in opts:
                skew[name] = opts['xy_skew']
        return {
            'active_shaper': active.get('[input_shaper]', {}),
            'saved_shaper': saved.get('[input_shaper]', {}),
            'rotation_distance': {
                'x': active.get('[stepper_x]', {}).get('rotation_distance'),
                'y': active.get('[stepper_y]', {}).get('rotation_distance'),
            },
            'skew_profiles': skew,
        }
    except Exception as e:
        return {'error': str(e)}


def read_moonraker():
    try:
        st = http_get_json('/printer/objects/query?configfile&print_stats&toolhead')['result']['status']
        settings = st.get('configfile', {}).get('settings', {})
        return {
            'ok': True,
            'state': st.get('print_stats', {}).get('state'),
            'filename': st.get('print_stats', {}).get('filename'),
            'live_shaper': settings.get('input_shaper', {}),
            'max_accel': st.get('toolhead', {}).get('max_accel'),
        }
    except Exception as e:
        return {'ok': False, 'error': str(e), 'live_shaper': {}}


def parse_log(text):
    reports = {'x': [], 'y': []}
    csv_map = {}
    save_lines = []
    notes = []
    live = {}
    cur_axis = None
    cur = None
    for line in text.splitlines():
        m = RE_AXIS_START.search(line)
        if m:
            cur_axis = m.group(1)
            cur = {'axis': cur_axis, 'fits': [], 'rec': None, 'accel': None, 'csv': None}
            continue
        if cur is not None:
            m = RE_FIT.search(line)
            if m:
                cur['fits'].append({
                    'name': m.group(1), 'freq': float(m.group(2)),
                    'vibr': float(m.group(3)), 'smoothing': float(m.group(4))})
                continue
            m = RE_REC.search(line)
            if m:
                cur['rec'] = {'name': m.group(2), 'freq': float(m.group(3))}
                continue
            m = RE_ACCEL.search(line)
            if m:
                cur['accel'] = int(m.group(2))
                continue
            m = RE_CSV.search(line)
            if m:
                cur['csv'] = m.group(1)
                csv_map[m.group(1)] = cur
                reports[cur_axis].append(cur)
                cur = None
                cur_axis = None
                continue
        m = RE_SAVE.search(line)
        if m:
            save_lines.append('%s = %s' % (m.group(1), m.group(2)))
        m = RE_LIVE.search(line)
        if m:
            live[m.group(1)] = {'type': m.group(2), 'freq': float(m.group(3))}
        if ('Calibration error:' in line or 'Shaper calibration data written' in line
                or 'ADXL345' in line):
            notes.append(line.strip()[:220])
    return {
        'reports': {a: (r[-1] if r else None) for a, r in reports.items()},
        'report_count': {a: len(r) for a, r in reports.items()},
        'csv_map': csv_map,
        'report_list': {a: r[-8:] for a, r in reports.items()},
        'live_shaper': live,
        'save_lines': save_lines[-12:],
        'notes': notes[-12:],
    }


def parse_csv_text(text, remote_path, mtime=None):
    lines = [l.strip() for l in text.splitlines() if l.strip()]
    if len(lines) < 3:
        return None
    header = lines[0].split(',')
    rows = []
    for l in lines[1:]:
        parts = l.split(',')
        try:
            rows.append([float(x) for x in parts])
        except ValueError:
            continue
    if not rows:
        return None
    shapers = []
    for idx, col in enumerate(header[5:], start=5):
        m = RE_SHAPER_COL.match(col)
        if m:
            shapers.append({'name': m.group(1), 'freq': float(m.group(2)), 'col': idx})
    m = RE_CSV_AXIS.search(os.path.basename(remote_path))
    axis = m.group(1) if m else 'x'
    psd_col = {'x': 1, 'y': 2}.get(axis, 4)
    band = [r for r in rows if 18 <= r[0] <= 150] or rows
    peak = max(band, key=lambda r: r[4])
    axis_peak = max(band, key=lambda r: r[psd_col])
    energy = sum(r[4] for r in band if r[0] <= 110)
    for sh in shapers:
        c = sh['col']
        vals = [r[c] for r in band if 20 <= r[0] <= 100 and c < len(r)]
        sh['min'] = min(vals) if vals else None
    step = max(1, len(band) // 130)
    chart = [{
        'f': round(r[0], 1), 'p': round(r[4], 2), 'a': round(r[psd_col], 2),
        's': [round(r[sh['col']], 3) if sh['col'] < len(r) else 0 for sh in shapers],
    } for r in band[::step]]
    return {
        'file': remote_path, 'mtime': mtime or time.time(), 'axis': axis,
        'peak_hz': round(peak[0], 1), 'peak_psd': round(peak[4], 1),
        'axis_peak_hz': round(axis_peak[0], 1),
        'axis_peak_psd': round(axis_peak[psd_col], 1),
        'energy': round(energy, 1), 'shapers': shapers, 'chart': chart,
    }


def list_csvs(loginfo):
    """Return ordered list of (mtime, path, axis) newest-first from log + logs dir."""
    items = {}
    # from klippy.log "Shaper calibration data written to ..."
    for p, rep in loginfo['csv_map'].items():
        m = RE_CSV_AXIS.search(os.path.basename(p))
        if not m:
            continue
        # timestamp from filename if available, else from log order (synthetic)
        ts = None
        tm = re.search(r'(\d{8}_\d{6})', p)
        if tm:
            try:
                ts = time.mktime(time.strptime(tm.group(1), '%Y%m%d_%H%M%S'))
            except ValueError:
                pass
        if ts is None:
            ts = time.time() - 60 * (len(loginfo['csv_map']) - len(items))
        items.setdefault(p, (ts, p, m.group(1)))
    # from /server/files/list?root=logs
    try:
        lst = http_get_json('/server/files/list?root=logs')['result']
        for f in lst:
            p = f['path']
            m = RE_CSV_AXIS.search(os.path.basename(p))
            if m:
                items.setdefault('/home/mks/printer_data/logs/' + p,
                                 (f.get('modified', 0), '/home/mks/printer_data/logs/' + p, m.group(1)))
    except Exception:
        pass
    return sorted(items.values(), reverse=True)


def load_history():
    try:
        with open(HIST, 'r') as f:
            return json.load(f)
    except Exception:
        return []


def save_history(h):
    try:
        with open(HIST, 'w') as f:
            json.dump(h[-150:], f)
    except Exception:
        pass


def history_log():
    """Раз в минуту читаем большой кусок klippy.log ради полной истории калибровок.

    Текущие графики и кнопки берут данные из маленького хвоста лога (быстро),
    а история собирается по всем «Shaper calibration data written to ...»,
    чтобы подряд проведённые калибровки не терялись.
    """
    now = time.time()
    if _history_log['lg'] is None or now - _history_log['ts'] > 60:
        _history_log.update({'ts': now, 'lg': parse_log(fetch_log_tail(8 * 1024 * 1024, ttl=60))})
    return _history_log['lg']


def build_snapshot():
    cfg = read_config()
    mr = read_moonraker()
    lg = parse_log(fetch_log_tail())
    live = dict(lg['live_shaper'])
    if not any(lg['report_count'].values()):
        now = time.time()
        if now - _fallback['ts'] > 120 or _fallback['lg'] is None:
            _fallback.update({'ts': now, 'lg': parse_log(fetch_log_tail(11 * 1024 * 1024, ttl=120))})
        lg = _fallback['lg']
        for a, v in live.items():
            lg['live_shaper'][a] = v
    if lg['live_shaper']:
        mr['startup_shaper'] = mr.get('live_shaper', {})
        live_cfg = {}
        for a, v in lg['live_shaper'].items():
            live_cfg['shaper_type_' + a] = v['type']
            live_cfg['shaper_freq_' + a] = v['freq']
        mr['live_shaper'] = live_cfg

    csvs = list_csvs(lg)
    # История видит все калибровки из лога, а не только последние из хвоста
    hist_csvs = list_csvs(history_log())
    merged = {(p, a): (t, p, a) for t, p, a in csvs}
    for t, p, a in hist_csvs:
        merged.setdefault((p, a), (t, p, a))
    all_csvs = sorted(merged.values(), reverse=True)

    history = load_history()
    known = {h.get('sig') for h in history}
    changed = False
    for mtime, path, axis in all_csvs[:40]:
        sig = path + '|' + str(round(mtime, 1))
        if sig in known:
            continue
        text = fetch_remote_csv(path)
        if not text:
            continue
        obj = parse_csv_text(text, path, mtime)
        if not obj:
            continue
        rep = history_log()['csv_map'].get(path) or lg['csv_map'].get(path)
        history.append({
            'sig': sig, 't': mtime, 'axis': axis, 'file': path,
            'peak_hz': obj['peak_hz'], 'peak_psd': obj['peak_psd'],
            'energy': obj['energy'], 'shaper': (rep or {}).get('rec'),
        })
        known.add(sig)
        changed = True

    axes = {}
    series = {}
    for a in ('x', 'y'):
        mine = [x for x in all_csvs if x[2] == a]
        parsed = []
        for mtime, path, _ in mine[:8]:
            text = fetch_remote_csv(path)
            if text:
                obj = parse_csv_text(text, path, mtime)
                if obj:
                    parsed.append(obj)
        series[a] = parsed
        cur = parsed[0] if parsed else None
        prev = parsed[1] if len(parsed) > 1 else None
        rep = lg['reports'].get(a)
        if cur:
            matched = lg['csv_map'].get(cur['file']) or history_log()['csv_map'].get(cur['file']) or rep
            if matched:
                cur['report'] = {
                    'rec': matched['rec'], 'fits': matched['fits'],
                    'accel': matched['accel'], 'csv': matched['csv']}
        elif rep:
            cur = {'file': rep.get('csv') or '', 'mtime': time.time(), 'axis': a,
                   'peak_hz': None, 'energy': None, 'report': {
                       'rec': rep['rec'], 'fits': rep['fits'],
                       'accel': rep['accel'], 'csv': rep['csv']}, 'chart': []}
        axes[a] = {'current': cur, 'previous': prev}
    if changed:
        history.sort(key=lambda r: r.get('t', 0))
        save_history(history)
    # Сортируем историю по времени уже в API: самые свежие замеры сверху
    return {
        'ts': time.time(), 'profile': CFG.get('profile', ''), 'printer': CFG.get('printer', ''),
        'config': cfg, 'moonraker': mr, 'axes': axes, 'series': series,
        'history': {a: sorted([h for h in history if h.get('axis') == a],
                              key=lambda r: r.get('t', 0), reverse=True)[:20]
                    for a in ('x', 'y')},
        'save_lines': lg['save_lines'], 'notes': lg['notes'],
        'report_count': lg['report_count'],
    }


HTML = r'''<!doctype html><html lang="ru"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>Q1 Pro — Resonance Monitor</title>
<style>
:root{--bg:#0e1116;--card:#171c24;--line:#2a3240;--txt:#e6edf3;--dim:#8b98a9;--x:#4cc9f0;--y:#f7b955;--ok:#4ade80;--bad:#f87171}
*{box-sizing:border-box}body{margin:0;background:var(--bg);color:var(--txt);font:14px/1.45 Segoe UI,system-ui,sans-serif}
header{display:flex;flex-wrap:wrap;gap:12px;align-items:center;justify-content:space-between;padding:12px 18px;background:#131820;border-bottom:1px solid var(--line)}
h1{font-size:17px;margin:0;font-weight:650}h1 span{color:var(--x)}
.pill{padding:3px 9px;border-radius:999px;background:#222b38;font-size:12px;color:var(--dim)}
.pill.ok{color:var(--ok)}.pill.bad{color:var(--bad)}
main{max-width:1500px;margin:0 auto;padding:14px 18px 40px}
.grid{display:grid;grid-template-columns:repeat(auto-fit,minmax(430px,1fr));gap:14px}
.card{background:var(--card);border:1px solid var(--line);border-radius:10px;padding:14px}
.card h2{margin:0 0 10px;font-size:15px;display:flex;justify-content:space-between;align-items:center}
.x{color:var(--x)}.y{color:var(--y)}
.kv{display:grid;grid-template-columns:repeat(auto-fit,minmax(120px,1fr));gap:8px;margin-bottom:10px}
.k{background:#11151c;border:1px solid var(--line);border-radius:7px;padding:7px 9px}
.k .l{font-size:11px;color:var(--dim);text-transform:uppercase;letter-spacing:.04em}
.k .v{font-size:17px;font-weight:650;font-variant-numeric:tabular-nums}
.k .s{font-size:11px;color:var(--dim)}
.delta{font-size:12px;font-weight:600}.dgood{color:var(--ok)}.dbad{color:var(--bad)}.dneu{color:var(--dim)}
svg{width:100%;height:200px;display:block;background:#0c1016;border:1px solid var(--line);border-radius:7px}
.legend{font-size:11px;color:var(--dim);margin-top:6px;display:flex;gap:14px;flex-wrap:wrap}
table{width:100%;border-collapse:collapse;font-size:12px;font-variant-numeric:tabular-nums}
td,th{padding:5px 7px;border-bottom:1px solid var(--line);text-align:left;white-space:nowrap}
th{color:var(--dim);font-weight:600;font-size:11px;text-transform:uppercase}
pre{margin:0;white-space:pre-wrap;word-break:break-word;font:12px/1.5 Consolas,monospace;color:#b9c6d6;max-height:220px;overflow:auto}
.full{grid-column:1/-1}.sec{font-size:12px;color:var(--dim);margin:14px 0 6px;text-transform:uppercase;letter-spacing:.06em}
.mono{font-family:Consolas,monospace}a{color:var(--x);text-decoration:none}
.act{background:#222b38;border:1px solid var(--line);color:var(--dim);padding:4px 10px;border-radius:999px;font:12px/1.3 inherit;cursor:pointer}
.act:hover{color:var(--txt);border-color:#3b4657}
.act.cal{color:var(--bad);border-color:#4a2b2b}
.act.cal:hover{background:#3d1a1a;border-color:var(--bad)}
.act:disabled{opacity:.5;cursor:not-allowed}
.shapers{display:flex;gap:6px;flex-wrap:wrap;margin-top:8px}
.chip{background:#11151c;border:1px solid var(--line);color:var(--dim);padding:3px 9px;border-radius:999px;font:11px/1.3 inherit;cursor:pointer;display:inline-flex;align-items:center;gap:6px}
.chip i{width:8px;height:8px;border-radius:50%;display:inline-block;opacity:.45}
.chip:hover{color:var(--txt);border-color:#3b4657}
.chip.on{color:var(--txt);border-color:var(--c);background:#1b222c}
.chip.on i{opacity:1;box-shadow:0 0 7px var(--c)}
.cmp-ctrls{display:flex;gap:14px;flex-wrap:wrap;align-items:flex-start;margin-bottom:10px}
.cmp-group{display:flex;flex-direction:column;gap:6px;min-width:220px}
.cmp-group .lbl{font-size:11px;color:var(--dim);text-transform:uppercase;letter-spacing:.05em}
.run-chips,.shapers{display:flex;gap:6px;flex-wrap:wrap}
.run-chip{background:#11151c;border:1px solid var(--line);color:var(--dim);padding:4px 10px;border-radius:7px;font:11px/1.3 inherit;cursor:pointer}
button.run-chip:hover{border-color:var(--bad);color:var(--txt)}
.run-chip:hover{color:var(--txt);border-color:#3b4657}
.run-chip.on{background:#1b2733;border-color:var(--x);color:var(--txt)}
.run-chip b{color:var(--x);font-variant-numeric:tabular-nums}
.run-chip em{color:var(--y);font-style:normal;font-variant-numeric:tabular-nums}
.cmp-hint{font-size:11px;color:var(--dim);line-height:1.4}
.hist-row{cursor:pointer}
.hist-row:hover{background:#1b222c}
.hist-cb{width:15px;height:15px;cursor:pointer;accent-color:var(--x);vertical-align:middle;margin:0}
#modal{position:fixed;inset:0;background:#000b;display:none;align-items:center;justify-content:center;padding:20px;z-index:100}
#modal.show{display:flex}
.modal-card{background:var(--card);border:1px solid var(--line);border-radius:12px;padding:18px;max-width:820px;width:100%;max-height:90vh;overflow:auto;box-shadow:0 12px 50px #000c}
.modal-head{display:flex;justify-content:space-between;align-items:center;gap:12px;margin-bottom:12px}
.modal-tabs{display:flex;gap:6px;margin-bottom:10px}
.ax-toggle{background:#11151c;border:1px solid var(--line);color:var(--dim);padding:4px 11px;border-radius:7px;font:12px/1.3 inherit;cursor:pointer}
.ax-toggle.on.x{color:var(--x);border-color:var(--x)}
.ax-toggle.on.y{color:var(--y);border-color:var(--y)}
#cmpChart{height:260px}
#toast{position:fixed;right:18px;bottom:18px;padding:8px 14px;border-radius:8px;font-size:12px;background:#1b222c;border:1px solid var(--line);color:var(--txt);box-shadow:0 6px 24px #0009;max-width:380px;opacity:0;pointer-events:none;transition:opacity .2s;z-index:99}
#toast.show{opacity:1}
#toast.ok{border-color:var(--ok);color:var(--ok)}
#toast.err{border-color:var(--bad);color:var(--bad)}
</style></head><body>
<header>
<h1>Q1 Pro <span>Resonance Monitor</span></h1>
<div style="display:flex;gap:10px;align-items:center;flex-wrap:wrap">
<div id="status"></div>
<div style="display:flex;gap:6px">
<button class="act cal" id="btnCalibrate" title="SHAPER_CALIBRATE (M901) — принтер будет двигаться и шуметь">⚡ Калибровка</button>
<button class="act" id="btnPing" title="M114 — проверка связи, без движения принтера">Проверка связи (M114)</button>
</div>
</div>
</header>
<div id="toast"></div>
<div id="modal"></div>
<main>
<div class="grid" id="cards"></div>
<div class="grid" style="margin-top:14px">
<div class="card full" id="cmpCard"><h2>Сравнение замеров (наложение осей X и Y)</h2><div id="cmpControls"></div><div id="cmpChart"></div><div id="cmpLegend" class="legend"></div><div id="cmpTable" style="margin-top:10px"></div></div>
<div class="card full"><h2>История калибровок (для натяжки ремней)</h2><div id="history"></div></div>
<div class="card"><h2>Активный конфиг / Klipper</h2><pre id="cfg"></pre></div>
<div class="card"><h2>Последние строки лога</h2><pre id="log"></pre></div>
</div>
</main>
<script>
const $=s=>document.querySelector(s);
const esc=s=>String(s==null?'—':s).replace(/[&<>"]/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;'}[c]));
const dt=t=>{if(!t)return '—';let d=new Date(t*1000);return d.toLocaleString('ru-RU',{hour12:false})};
const SHAPER_COLORS={zv:'#ef4444',mzv:'#a855f7',ei:'#22c55e','2hump_ei':'#eab308','3hump_ei':'#06b6d4',zv_hzb:'#f97316',mzv_hzb:'#ec4899',ei_hzb:'#14b8a6'};
const FALLBACK_COLORS=['#ef4444','#a855f7','#22c55e','#eab308','#06b6d4'];
const shaperColor=(n,i)=>SHAPER_COLORS[n]||FALLBACK_COLORS[i%FALLBACK_COLORS.length];
const shaperKey=s=>s.name+'('+s.freq.toFixed(1)+')';
let sel={x:new Set(),y:new Set()};
try{let raw=JSON.parse(localStorage.getItem('q1pr_sel')||'{}');
  ['x','y'].forEach(a=>sel[a]=new Set(raw[a]||[]));}catch(e){}
function saveSel(){try{localStorage.setItem('q1pr_sel',JSON.stringify({x:[...sel.x],y:[...sel.y]}));}catch(e){}}
let lastData=null;
// Состояние блока сравнения: выбранные замеры, оси и шейперы
let cmp={runs:[],axes:{x:true,y:true},shapers:new Set()};
try{let c=JSON.parse(localStorage.getItem('q1pr_cmp')||'{}');
  cmp.runs=c.runs||[];cmp.axes={x:c.axes?.x!==false,y:c.axes?.y!==false};cmp.shapers=new Set(c.shapers||[]);cmp.seen=c.seen||0;cmp.init=!!c.init;}catch(e){}
function saveCmp(){try{localStorage.setItem('q1pr_cmp',JSON.stringify({runs:cmp.runs,axes:cmp.axes,shapers:[...cmp.shapers],seen:cmp.seen,init:cmp.init}));}catch(e){}}
const X_COLOR='#4cc9f0', Y_COLOR='#f7b955';
function cmpRunList(d){
  let map={};
  ['x','y'].forEach(a=>(d.series?.[a]||[]).forEach(o=>{
    let k=String(Math.round(o.mtime));
    if(!map[k])map[k]={key:k,t:o.mtime,x:null,y:null};
    map[k][a]=o;
    if(o.mtime>map[k].t)map[k].t=o.mtime;
  }));
  return Object.values(map).sort((u,v)=>v.t-u.t);
}
function cmpSelected(runs){
  // Возвращаем ровно то, что пользователь отметил чекбоксами.
  // По умолчанию (первый запуск) — два последних замера.
  if(!cmp.init && runs.length){cmp.init=true;cmp.runs=runs.slice(0,2).map(r=>r.key);saveCmp();}
  return (Array.isArray(cmp.runs)?cmp.runs:[]).filter(k=>runs.some(r=>r.key===k));
}
function cmpShaperList(selRuns){
  // В сравнении выбираем ВИДЫ шейперов (zv, mzv, ei...), а не частоты каждой оси
  let out=new Map();
  selRuns.forEach(r=>['x','y'].forEach(a=>{
    let o=r[a];if(!o)return;
    (o.shapers||[]).forEach(s=>{if(!out.has(s.name))out.set(s.name,s);});
  }));
  return [...out.entries()];
}
function cmpChartHTML(selRuns,shapers){
  let W=1200,H=260,PL=48,PR=16,PT=14,PB=26;
  let pts=[];
  selRuns.forEach((r,ri)=>['x','y'].forEach(a=>{
    let o=r[a];if(o&&cmp.axes[a])pts=pts.concat(o.chart||[]);
  }));
  if(!pts.length)return `<svg viewBox="0 0 ${W} ${H}"><text x="20" y="130" fill="#6d7b8e" font-size="13">Нет данных для сравнения</text></svg>`;
  let maxP=Math.max(...pts.map(p=>Math.sqrt(p.p)))*1.1||1;
  let X=f=>PL+(f-18)/(152-18)*(W-PL-PR);
  let Y=v=>H-PB-(Math.sqrt(Math.max(0,v))/maxP)*(H-PT-PB);
  let path=(ps,val)=>ps.map((p,i)=>(i?'L':'M')+X(p.f).toFixed(1)+','+Y(val(p)).toFixed(1)).join(' ');
  let out=`<svg viewBox="0 0 ${W} ${H}">`;
  for(let f=20;f<=150;f+=20)out+=`<line x1="${X(f)}" y1="${PT}" x2="${X(f)}" y2="${H-PB}" stroke="#222b38"/><text x="${X(f)}" y="${H-6}" fill="#6d7b8e" font-size="10" text-anchor="middle">${f}</text>`;
  for(let i=1;i<=3;i++){let y=H-PB-i*(H-PT-PB)/4;out+=`<line x1="${PL}" y1="${y}" x2="${W-PR}" y2="${y}" stroke="#1d2531"/>`}
  // Уровень 3: кривые выбранных шейперов (свежий ярче, прошлый приглушённее)
  let picked=shapers.filter(([k])=>cmp.shapers.has(k));
  if(picked.length){
    selRuns.forEach((r,ri)=>{
      let lvl=ri===0?{w:1.7,op:.6,dash:''}:{w:1.2,op:Math.max(.16,.34-ri*.08),dash:'3 3'};
      ['x','y'].forEach(a=>{
        let o=r[a];if(!o||!cmp.axes[a])return;
        picked.forEach(([k,s])=>{
          let i=(o.shapers||[]).findIndex(t=>t.name===k);
          if(i<0)return;
          let ps=(o.chart||[]).map(p=>({f:p.f,p:(p.s[i]||0)*o.peak_psd*0.9}));
          out+=`<path d="${path(ps,p=>p.p)}" fill="none" stroke="${shaperColor(s.name,i)}" stroke-width="${lvl.w}" opacity="${lvl.op}"${lvl.dash?' stroke-dasharray="'+lvl.dash+'"':''}/>`;
        });
      });
    });
  }
  // Уровень 2: предыдущие замеры (чем старше, тем мягче акцент)
  for(let ri=selRuns.length-1;ri>=1;ri--){
    let r=selRuns[ri],w=ri===1?2.4:1.8,op=ri===1?.8:Math.max(.35,.65-(ri-1)*.15);
    ['x','y'].forEach(a=>{
      let o=r[a];if(!o||!cmp.axes[a])return;
      out+=`<path d="${path(o.chart||[],p=>p.p)}" fill="none" stroke="${a==='x'?X_COLOR:Y_COLOR}" stroke-width="${w}" stroke-dasharray="6 4" opacity="${op}"/>`;
    });
  }
  // Уровень 1: самый свежий замер — главный акцент
  let fresh=selRuns[0];
  if(fresh)['x','y'].forEach(a=>{
    let o=fresh[a];if(!o||!cmp.axes[a])return;
    out+=`<path d="${path(o.chart||[],p=>p.p)}" fill="none" stroke="${a==='x'?X_COLOR:Y_COLOR}" stroke-width="3.2"/>`;
    if(o.peak_hz)out+=`<line x1="${X(o.peak_hz)}" y1="${PT}" x2="${X(o.peak_hz)}" y2="${H-PB}" stroke="${a==='x'?X_COLOR:Y_COLOR}" stroke-dasharray="2 3" opacity=".6"/>`;
  });
  return out+'</svg>';
}
function renderCmp(d){
  if(!d.series)return;
  let runs=cmpRunList(d);
  if(!runs.length){$('#cmpCard').style.display='none';return;}
  // Если появился новый замер — автоматически ставим его в сравнение вместе с предыдущим
  if(cmp.seen && runs[0]?.t > cmp.seen + 1){cmp.runs=runs.slice(0,2).map(r=>r.key);saveCmp();}
  cmp.seen=runs[0]?.t||0;
  let keys=cmpSelected(runs);
  let selRuns=keys.map(k=>runs.find(r=>r.key===k)).filter(Boolean);
  let shapers=cmpShaperList(selRuns);

  let ctrlSig=JSON.stringify([keys,cmp.axes,[...cmp.shapers],shapers.map(([k])=>k),runs.length]);
  if(ctrlSig!==cmp._ctrlSig){
    cmp._ctrlSig=ctrlSig;
    $('#cmpControls').innerHTML=`
    <div class="cmp-ctrls">
      <div class="cmp-group"><div class="lbl">Выбранные замеры</div>
        <div class="cmp-hint">Отмечайте чекбоксами в <a href="#history">Истории калибровок</a> ниже (по умолчанию — два последних)</div>
        <div class="run-chips">${selRuns.map((r,i)=>`<button class="run-chip on" data-cmp-toggle="${esc(r.key)}" title="Клик — убрать замер из сравнения">${i===0?'<b>свежий</b> · ':(i===1?'<b>прошлый</b> · ':'')}${dt(r.t)}</button>`).join('')}</div></div>
      <div class="cmp-group"><div class="lbl">Оси</div><div class="run-chips">
        <button class="ax-toggle x${cmp.axes.x?' on':''}" data-ax="x">Ось X</button>
        <button class="ax-toggle y${cmp.axes.y?' on':''}" data-ax="y">Ось Y</button>
      </div></div>
      <div class="cmp-group"><div class="lbl">Шейперы (3-й уровень акцента)</div>
        <div class="shapers">${shapers.map(([k,s],i)=>{
          let cc=shaperColor(s.name,i),on=cmp.shapers.has(k);
          return `<button class="chip${on?' on':''}" data-cmp-shaper="${esc(k)}" style="--c:${cc}" title="Клик по шейперу — подсветить (можно несколько)"><i style="background:${cc}"></i>${esc(s.name)} ${s.freq.toFixed(1)} Гц</button>`;
        }).join('')}</div></div>
    </div>`;
  }
  // Меньше двух выбранных замеров — блок сравнения вообще не отображается
  if(selRuns.length<2){$('#cmpCard').style.display='none';return;}
  $('#cmpCard').style.display='';
  $('#cmpChart').innerHTML=cmpChartHTML(selRuns,shapers);
  $('#cmpLegend').innerHTML=`<span><b style="color:${X_COLOR}">━</b> свежий X</span><span><b style="color:${Y_COLOR}">━</b> свежий Y</span>
    <span><b style="color:${X_COLOR}">┄</b> прошлый X</span><span><b style="color:${Y_COLOR}">┄</b> прошлый Y</span>
    <span>тонкие линии — выбранные шейперы (свежий ярче)</span>`;
  let rows=[];
  selRuns.forEach((r,i)=>['x','y'].forEach(a=>{
    let o=r[a];if(!o)return;
    rows.push(`<tr><td>${i===0?'<b>свежий</b>':(i===1?'<b>прошлый</b>':''+i)}</td><td>${dt(r.t)}</td><td class="${a}">${a.toUpperCase()}</td><td>${o.peak_hz}</td><td>${o.peak_psd}</td><td>${Math.round(o.energy)}</td><td>${esc((o.report?.rec)?o.report.rec.name+' '+o.report.rec.freq+' Hz':'—')}</td></tr>`);
  }));
  $('#cmpTable').innerHTML=rows.length?`<table><tr><th>Акцент</th><th>Время</th><th>Ось</th><th>Пик Гц</th><th>PSD</th><th>Энергия</th><th>Рекомендация</th></tr>${rows.join('')}</table>`:'';
}
let detailKey=null,detailAxis='x';
function openDetail(rk,axis){
  detailKey=rk;detailAxis=axis||'x';
  renderDetail();$('#modal').className='show';
}
function closeModal(){$('#modal').className='';detailKey=null;}
function renderDetail(){
  if(!lastData||!detailKey)return;
  let runs=cmpRunList(lastData),r=runs.find(x=>x.key===detailKey);
  if(!r){closeModal();return;}
  let av=['x','y'].filter(a=>r[a]);
  if(!av.includes(detailAxis))detailAxis=av[0];
  let o=r[detailAxis],col=detailAxis==='x'?X_COLOR:Y_COLOR;
  let keys=cmpSelected(runs),inCmp=keys.includes(r.key);
  let rec=o.report?.rec;
  $('#modal').innerHTML=`<div class="modal-card">
    <div class="modal-head"><h2 style="margin:0">Замер ${dt(r.t)}</h2>
      <button class="act" data-close-modal>✕ Закрыть</button></div>
    <div class="modal-tabs">
      ${av.map(a=>`<button class="ax-toggle ${a}${detailAxis===a?' on':''}" data-detail-axis="${a}">Ось ${a.toUpperCase()}</button>`).join('')}
      <button class="run-chip${inCmp?' on':''}" data-cmp-toggle="${esc(r.key)}" title="Включить/убрать замер из сравнения">${inCmp?'✓ В сравнении':'+ В сравнение'}</button>
    </div>
    <div class="kv">
      <div class="k"><div class="l">Пик резонанса</div><div class="v">${esc(o.peak_hz)} Гц</div><div class="s">PSD ${o.peak_psd}</div></div>
      <div class="k"><div class="l">Энергия 20–110 Гц</div><div class="v">${Math.round(o.energy)}</div></div>
      <div class="k"><div class="l">Рекомендовано</div><div class="v">${esc(rec?.name||'—')}</div><div class="s">${esc(rec?rec.freq+' Hz':'—')}</div></div>
    </div>
    ${chart(o,col,null,null,detailAxis)}
    <div class="shapers">${(o.shapers||[]).map((s,i)=>{
      let k=shaperKey(s),cc=shaperColor(s.name,i),on=(sel[detailAxis]||new Set()).has(k);
      return `<button class="chip${on?' on':''}" data-axis="${detailAxis}" data-key="${esc(k)}" style="--c:${cc}"><i style="background:${cc}"></i>${esc(s.name)} ${s.freq.toFixed(1)}</button>`;
    }).join('')}</div>
    <div class="sec">Подгонка шейперов</div>
    <table><tr><th>Shaper</th><th>Hz</th><th>Vibr</th><th>Smooth</th><th>Min*</th></tr>
      ${(o.report?.fits||[]).map(f=>`<tr><td>${esc(f.name)}</td><td>${f.freq.toFixed(1)}</td><td>${f.vibr.toFixed(1)}%</td><td>${f.smoothing.toFixed(3)}</td><td>${esc((o.shapers||[]).find(s=>s.name===f.name&&Math.abs(s.freq-f.freq)<0.2)?.min?.toFixed(3)||'—')}</td></tr>`).join('')}
    </table>
    <div class="legend">Файл: ${esc((o.file||'').split('/').pop())}</div>
  </div>`;
}
function dlt(cur,prev,unit,invert){
  if(cur==null||prev==null)return '';
  let d=cur-prev;if(Math.abs(d)<0.05)return '<span class="delta dneu">±0</span>';
  let good=invert?d<0:d>0;
  return `<span class="delta ${good?'dgood':'dbad'}">${d>0?'+':''}${d.toFixed(1)}${unit||''}</span>`;
}
function chart(item,color,prev,activeFreq,axis){
  let W=600,H=200,PL=42,PR=12,PT=12,PB=24;
  let all=(item?.chart||[]).concat(prev?.chart||[]);
  if(!all.length)return `<svg viewBox="0 0 ${W} ${H}"><text x="20" y="100" fill="#6d7b8e" font-size="13">Нет CSV — запусти SHAPER_CALIBRATE</text></svg>`;
  let maxP=Math.max(...all.map(p=>Math.sqrt(p.p)))*1.1||1;
  let X=f=>PL+(f-18)/(152-18)*(W-PL-PR);
  let Y=v=>H-PB-(Math.sqrt(Math.max(0,v))/maxP)*(H-PT-PB);
  let line=pts=>pts.map((p,i)=>(i?'L':'M')+X(p.f).toFixed(1)+','+Y(p.p).toFixed(1)).join(' ');
  let out=`<svg viewBox="0 0 ${W} ${H}">`;
  for(let f=20;f<=150;f+=20)out+=`<line x1="${X(f)}" y1="${PT}" x2="${X(f)}" y2="${H-PB}" stroke="#222b38"/><text x="${X(f)}" y="${H-6}" fill="#6d7b8e" font-size="10" text-anchor="middle">${f}</text>`;
  for(let i=1;i<=3;i++){let y=H-PB-i*(H-PT-PB)/4;out+=`<line x1="${PL}" y1="${y}" x2="${W-PR}" y2="${y}" stroke="#1d2531"/>`}
  if(prev?.chart?.length)out+=`<path d="${line(prev.chart)}" fill="none" stroke="#9aa8ba" stroke-width="2" stroke-dasharray="5 3" opacity=".95"/>`;
  let sh=item?.shapers||[],picked=sel[axis]||new Set(),any=picked.size>0;
  sh.forEach((s,i)=>{let pts=(item.chart||[]).map(p=>({f:p.f,p:(p.s[i]||0)*item.peak_psd*0.9}));
    let on=picked.has(shaperKey(s)),c=shaperColor(s.name,i);
    let op=any?(on?1:.12):.45, w=any?(on?2.6:.9):1.1;
    out+=`<path d="${line(pts)}" fill="none" stroke="${c}" stroke-width="${w}" opacity="${op}"/>`});
  if(item?.chart?.length)out+=`<path d="${line(item.chart)}" fill="none" stroke="${color}" stroke-width="2"/>`;
  if(item?.peak_hz)out+=`<line x1="${X(item.peak_hz)}" y1="${PT}" x2="${X(item.peak_hz)}" y2="${H-PB}" stroke="${color}" stroke-dasharray="2 3" opacity=".7"/>`;
  if(activeFreq)out+=`<line x1="${X(activeFreq)}" y1="${PT}" x2="${X(activeFreq)}" y2="${H-PB}" stroke="#4ade80" stroke-width="1.5" opacity=".9"/>`;
  return out+'</svg>';
}
function card(a,d,mr){
  let c=d.current,p=d.previous,rep=c?.report;
  let col=a==='x'?'var(--x)':'var(--y)';
  let live=(mr.live_shaper||{})['shaper_type_'+a]||'—';
  let liveF=(mr.live_shaper||{})['shaper_freq_'+a];
  let rec=rep?.rec;
  return `<div class="card"><h2><span class="${a}">Ось ${a.toUpperCase()}</span>
    <a href="/csv?axis=${a}">CSV ↓</a></h2>
  <div class="kv">
    <div class="k"><div class="l">Klipper live (активно)</div><div class="v">${esc(live)}</div><div class="s">${esc(liveF!=null?liveF+' Hz':'—')}</div></div>
    <div class="k"><div class="l">Рекомендовано (замер)</div><div class="v">${esc(rec?.name||'—')}</div><div class="s">${esc(rec?rec.freq+' Hz':'—')}</div></div>
    <div class="k"><div class="l">Пик резонанса</div><div class="v">${esc(c?.peak_hz!=null?c.peak_hz+' Гц':'—')}</div><div class="s">${dlt(c?.peak_hz,p?.peak_hz,' Гц',false)}</div></div>
    <div class="k"><div class="l">Энергия 20–110 Гц</div><div class="v">${esc(c?.energy!=null?Math.round(c.energy):'—')}</div><div class="s">${dlt(c?.energy,p?.energy,'',true)}</div></div>
  </div>
  ${chart(c,col,p,parseFloat(liveF),a)}
  <div class="shapers">${(c?.shapers||[]).map((s,i)=>{
    let k=shaperKey(s),cc=shaperColor(s.name,i),on=(sel[a]||new Set()).has(k);
    return `<button class="chip${on?' on':''}" data-axis="${a}" data-key="${esc(k)}" style="--c:${cc}" title="Выделить/скрыть кривую шейпера"><i style="background:${cc}"></i>${esc(s.name)} ${s.freq.toFixed(1)}</button>`;
  }).join('')}</div>
  <div class="legend"><span><b style="color:${col}">━</b> последний PSD</span>
    <span><b style="color:#9aa8ba">┄</b> предыдущий</span>
    <span><b style="color:#4ade80">│</b> активный шейпер</span>
    <span>клик по шейперу чтобы выделить</span></div>
  <div class="sec">Подгонка шейперов · ${esc(c?dt(c.mtime):'—')}</div>
  <table><tr><th>Shaper</th><th>Hz</th><th>Vibr</th><th>Smooth</th><th>Min*</th></tr>
  ${(rep?.fits||[]).map(f=>`<tr><td>${esc(f.name)}</td><td>${f.freq.toFixed(1)}</td><td>${f.vibr.toFixed(1)}%</td><td>${f.smoothing.toFixed(3)}</td><td>${esc((c?.shapers||[]).find(s=>s.name===f.name&&Math.abs(s.freq-f.freq)<0.2)?.min?.toFixed(3)||'—')}</td></tr>`).join('')}
  </table>
  <div class="legend">* Min — остаточная вибрация из CSV (меньше лучше). Файл: ${esc(c?c.file.split('/').pop():'—')}</div>
  </div>`;
}
function render(d){
  lastData=d;
  let mr=d.moonraker,cfg=d.config,st=(mr.state||'?').toUpperCase();
  $('#status').innerHTML=`<span class="pill ${mr.ok?'ok':'bad'}">Moonraker ${mr.ok?'OK':'ERR'}</span>
    <span class="pill ${st==='READY'?'ok':''}">${esc(st)}</span>
    <span class="pill">обновлено ${new Date(d.ts*1000).toLocaleTimeString('ru-RU',{hour12:false})}</span>
    <span class="pill">замеров в логе: X ${d.report_count.x} / Y ${d.report_count.y}</span>
    ${d.profile?'<span class="pill">'+esc(d.profile)+'</span>':''}`;
  let cardsSig=JSON.stringify([
    d.axes.x?.current?.file,d.axes.y?.current?.file,
    mr.live_shaper,[...sel.x],[...sel.y],d.moonraker.state]);
  if(cardsSig!==render._cardsSig){render._cardsSig=cardsSig;
    $('#cards').innerHTML=card('x',d.axes.x,mr)+card('y',d.axes.y,mr);}
  renderCmp(d);
  // Одна строка = один замер (пара X+Y), один чекбокс на замер
  let byRun=new Map();
  ['x','y'].forEach(a=>(d.history[a]||[]).forEach(h=>{
    let rk=String(Math.round(h.t));
    if(!byRun.has(rk))byRun.set(rk,{key:rk,t:h.t,x:null,y:null});
    let g=byRun.get(rk);g[a]=h;if(h.t>g.t)g.t=h.t;
  }));
  let runsHist=[...byRun.values()].sort((u,v)=>v.t-u.t);
  let cmpKeys=new Set(cmpSelected(cmpRunList(d)));
  let histSig=runsHist.slice(0,20).map(r=>r.t+':'+(r.x?.file||'')+':'+(r.y?.file||'')).join('|');
  if(histSig!==render._histSig){
    render._histSig=histSig;
    $('#history').innerHTML=runsHist.length?`<table><tr><th style="width:30px" title="Включить замер в сравнение">✓</th><th>Время</th><th>Пик X</th><th>Пик Y</th><th>Энергия X</th><th>Энергия Y</th><th>Рекомендация X / Y</th></tr>
      ${runsHist.slice(0,20).map(r=>{let on=cmpKeys.has(r.key);
        let rec=a=>r[a]?.shaper?esc(r[a].shaper.name+' '+r[a].shaper.freq+' Hz'):'—';
        return `<tr class="hist-row" data-detail="${r.key}" data-axis="x" title="Клик — открыть замер">
        <td><input type="checkbox" class="hist-cb" data-run="${r.key}"${on?' checked':''} title="Включить в сравнение"></td>
        <td>${dt(r.t)}</td>
        <td class="x">${r.x?.peak_hz??'—'}</td><td class="y">${r.y?.peak_hz??'—'}</td>
        <td>${r.x?Math.round(r.x.energy):'—'}</td><td>${r.y?Math.round(r.y.energy):'—'}</td>
        <td>${rec('x')} / ${rec('y')}</td></tr>`;
      }).join('')}</table>`:'<pre>Пока нет записанных замеров. Запусти SHAPER_CALIBRATE (M901) — данные появятся здесь автоматически.</pre>';
  }
  let s=cfg.active_shaper||{},sv=cfg.saved_shaper||{};
  $('#cfg').textContent=
    '[input_shaper] printer.cfg:\n'+(Object.keys(s).length?Object.entries(s).map(([k,v])=>'  '+k+' = '+v).join('\n'):'  (нет)')+
    '\n\n[input_shaper] SAVE_CONFIG:\n'+(Object.keys(sv).length?Object.entries(sv).map(([k,v])=>'#*# '+k+' = '+v).join('\n'):'  (пусто)')+
    '\n\nKlipper live:\n'+(Object.keys(mr.live_shaper||{}).length?Object.entries(mr.live_shaper).map(([k,v])=>'  '+k+' = '+v).join('\n'):'  (нет)')+
    '\n\nrotation_distance: X='+esc(cfg.rotation_distance?.x)+'  Y='+esc(cfg.rotation_distance?.y)+
    '\nSKEW: '+Object.entries(cfg.skew_profiles||{}).map(([k,v])=>k+' xy_skew='+v).join(', ');
  $('#log').textContent=(d.notes||[]).slice().reverse().join('\n')||'(нет сообщений калибровки)';
}
let toastTimer=null;
function toast(msg,cls){
  let t=$('#toast');t.textContent=msg;t.className='show '+(cls||'');
  clearTimeout(toastTimer);toastTimer=setTimeout(()=>{t.className=''},4000);
}
async function postGcode(script){
  let r=await fetch('/gcode',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({script:script})});
  return await r.json();
}
async function runCalibrate(){
  if(!confirm('Запустить SHAPER_CALIBRATE (M901)? Принтер будет двигаться и шуметь.')) return;
  let btn=$('#btnCalibrate');btn.disabled=true;
  try{
    let data=await postGcode('SHAPER_CALIBRATE FREQ_START=20 FREQ_END=150');
    toast(data.ok?'Калибровка запущена на принтере':('Ошибка: '+data.error),data.ok?'ok':'err');
  }catch(e){toast('Ошибка связи: '+e,'err');}
  btn.disabled=false;
}
async function pingPrinter(){
  let btn=$('#btnPing');btn.disabled=true;
  try{
    let data=await postGcode('M114');
    toast(data.ok?'M114 OK — принтер отвечает':('Ошибка: '+data.error),data.ok?'ok':'err');
  }catch(e){toast('Ошибка связи: '+e,'err');}
  btn.disabled=false;
}
$('#btnCalibrate').onclick=runCalibrate;
$('#btnPing').onclick=pingPrinter;
// Точечное обновление блока сравнения без пересоздания таблицы истории
// (перерисовка чекбокса внутри его own change-обработчика замораживает ввод)
function refreshCmp(){
  if(!lastData)return;
  renderCmp(lastData);
  let keys=new Set(cmpSelected(cmpRunList(lastData)));
  document.querySelectorAll('.hist-cb').forEach(cb=>{
    let want=keys.has(cb.dataset.run);
    if(cb.checked!==want)cb.checked=want;
  });
  if(detailKey)renderDetail();
}
document.addEventListener('click',e=>{
  if(e.target.id==='modal'||e.target.closest('[data-close-modal]')){closeModal();return;}
  if(e.target.closest('.hist-cb')){e.stopPropagation();return;} // change-обработчик ниже
  let ct=e.target.closest('[data-cmp-toggle]');
  if(ct){toggleCmpRun(ct.dataset.cmpToggle);refreshCmp();return;}
  let da=e.target.closest('[data-detail-axis]');
  if(da){detailAxis=da.dataset.detailAxis;renderDetail();return;}
  let row=e.target.closest('.hist-row');
  if(row){openDetail(row.dataset.detail,row.dataset.axis);return;}
  let ax=e.target.closest('[data-ax]');
  if(ax){let a=ax.dataset.ax;
    if(cmp.axes[a]&&!Object.values(cmp.axes).some(Boolean))return;
    cmp.axes[a]=!cmp.axes[a];saveCmp();refreshCmp();return;}
  let cs=e.target.closest('[data-cmp-shaper]');
  if(cs){let k=cs.dataset.cmpShaper;
    if(cmp.shapers.has(k))cmp.shapers.delete(k);else cmp.shapers.add(k);
    saveCmp();refreshCmp();return;}
  let b=e.target.closest('.chip');if(!b)return;
  let a=b.dataset.axis,k=b.dataset.key;
  if(!sel[a])sel[a]=new Set();
  if(sel[a].has(k))sel[a].delete(k);else sel[a].add(k);
  saveSel();if(lastData){render(lastData);if(detailKey)renderDetail();}
});
function toggleCmpRun(k){
  let i=cmp.runs.indexOf(k);
  if(i>=0)cmp.runs.splice(i,1);
  else cmp.runs.push(k);
  saveCmp();return true;
}
document.addEventListener('change',e=>{
  let cb=e.target.closest('.hist-cb');
  if(!cb)return;
  e.stopPropagation();
  toggleCmpRun(cb.dataset.run);
  refreshCmp();
});
async function poll(){
  try{let r=await fetch('/api'+'?_='+Date.now());render(await r.json());}
  catch(e){$('#status').innerHTML='<span class="pill bad">Ошибка опроса: '+esc(e)+'</span>';}
}
poll();setInterval(poll,1500);
</script></body></html>'''


class Handler(BaseHTTPRequestHandler):
    def log_message(self, fmt, *args):
        pass

    def send(self, code, body, ctype):
        if isinstance(body, str):
            body = body.encode('utf-8')
        self.send_response(code)
        self.send_header('Content-Type', ctype)
        self.send_header('Content-Length', str(len(body)))
        self.send_header('Cache-Control', 'no-store')
        try:
            self.end_headers()
            self.wfile.write(body)
        except (BrokenPipeError, ConnectionAbortedError, ConnectionResetError):
            pass

    def do_GET(self):
        path = self.path.split('?', 1)[0]
        if path == '/' or path == '/index.html':
            self.send(200, HTML, 'text/html; charset=utf-8')
        elif path == '/api':
            try:
                self.send(200, json.dumps(build_snapshot()), 'application/json')
            except (BrokenPipeError, ConnectionAbortedError, ConnectionResetError):
                pass
            except Exception as e:
                self.send(500, json.dumps({'error': str(e)}), 'application/json')
        elif path == '/csv':
            axis = self.path.split('axis=', 1)[1][:1] if 'axis=' in self.path else 'x'
            csvs = list_csvs(parse_log(fetch_log_tail()))
            mine = [x for x in csvs if x[2] == axis]
            data = fetch_remote_csv(mine[0][1]) if mine else None
            if data:
                self.send(200, data, 'text/csv; charset=utf-8')
            else:
                self.send(404, 'no csv', 'text/plain')
        else:
            self.send(404, 'not found', 'text/plain')

    def do_POST(self):
        path = self.path.split('?', 1)[0]
        if path != '/gcode':
            self.send(404, 'not found', 'text/plain')
            return
        try:
            length = int(self.headers.get('Content-Length', 0))
            body = self.rfile.read(length).decode('utf-8') if length else ''
            data = json.loads(body) if body else {}
            script = data.get('script', '').strip()
            if not script:
                self.send(400, json.dumps({'ok': False, 'error': 'script is required'}), 'application/json')
                return
            url = PRINTER + '/printer/gcode/script?script=' + urllib.parse.quote(script)
            req = urllib.request.Request(url, method='POST')
            with urllib.request.urlopen(req, timeout=10) as r:
                resp = r.read().decode('utf-8', errors='replace')
            self.send(200, json.dumps({'ok': True, 'response': resp}), 'application/json')
        except Exception as e:
            self.send(500, json.dumps({'ok': False, 'error': str(e)}), 'application/json')


def main():
    srv = ThreadingHTTPServer((BIND, PORT), Handler)
    print('Resonance monitor: http://localhost:%d  (printer %s)' % (PORT, PRINTER), flush=True)
    print('Profile: %s | Config: %s | History: %s' % (
        CFG.get('profile') or '(cli/defaults)', CFG['config_path'] or '(defaults)', HIST), flush=True)
    if sys.stdin.isatty():
        threading.Timer(0.6, lambda: webbrowser.open('http://localhost:%d' % PORT)).start()
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        pass


if __name__ == '__main__':
    main()
