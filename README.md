# Q1 Pro Resonance Monitor

Веб-страница для живой слежки за калибровками input shaper и резонансов при натяжке ремней CoreXY (Qidi Q1 Pro, но подойдёт любому Klipper + Moonraker).

**Ничего не ставится и не пишется на принтер.** Всё работает локально на ноутбуке/ПК, данные берутся по HTTP из Moonraker.

## Что показывает

- **Активные значения шейперов** (Klipper live, включая `SET_INPUT_SHAPER` без перезапуска) и значения из `printer.cfg`
- **Последний отчёт `SHAPER_CALIBRATE`**: рекомендованный шейпер, таблица `Fitted shaper` (частота, вибрации, сглаживание), сообщения об ошибках ADXL345
- **Интерактивный график PSD** из `calibration_data_*.csv`: наложение предыдущего замера, кривые откликов всех шейперов с фиксированным цветом для каждого шейпера и чипы под графиком для **множественного выделения** нужных кривых (выбранные подсвечиваются, остальные приглушаются; выбор сохраняется в браузере)
- **Пик резонанса и энергия 20–110 Гц** с дельтой к предыдущему замеру
- **Историю всех замеров** (для сравнения при подтяжке ремней)
- `rotation_distance`, профиль `[skew_correction]`, состояние печати

Обновление каждые 1.5 с без перезагрузки страницы.

## Установка — одна команда

### Любая ОС с Python 3 (Linux / macOS / Windows)

```bash
python -c "import urllib.request,exec;exec(urllib.request.urlopen('https://raw.githubusercontent.com/Hapk0T/q1pro-resonance-monitor/main/install.py').read())"
```
(на Linux/macOS используйте `python3` вместо `python`)

При **первом запуске** спросит адрес принтера, имя, SSH-пользователя, пароль (скрытый ввод, можно пропустить) и отпечаток хостового ключа (для Q1 Pro подставляется известный по умолчанию), затем запомнит профиль. При **каждом следующем запуске** покажет нумерованное меню сохранённых принтеров (как `zapret service.bat`), выбранный последний запоминается. Можно добавлять несколько принтеров, менять пароль и удалять профили.

```
  Q1 Pro Resonance Monitor — printer selection
  -------------------------------------------
  1. Q1 Pro                http://192.168.0.16 *
  -------------------------------------------
  A. Add printer     E. Edit password     D. Delete printer     0. Exit
  Select option (1-1, default: 1):
```

При автозапуске (systemd / Startup, без терминала) меню не показывается — автоматически берётся последний выбранный профиль.

## Запуск нескольких принтеров

Запустите `python install.py` (или `python resonance_monitor.py --menu`) и добавьте несколько профилей. При запуске монитора выбирайте нужный из меню. Можно также указать профиль напрямую:

```bash
python resonance_monitor.py --profile Q1_Pro
python resonance_monitor.py --printer 192.168.0.16 --port 8089
python resonance_monitor.py --no-menu   # сразу последний профиль без меню
```


```
  Q1 Pro Resonance Monitor — printer selection
  -------------------------------------------
  1. Q1 Pro                http://192.168.0.16 *
  -------------------------------------------
  A. Add printer     E. Edit password     D. Delete printer     0. Exit
  Select option (1-1, default: 1):
```

При автозапуске (systemd / Startup, без терминала) меню не показывается — автоматически берётся последний выбранный профиль.

### Linux / macOS

```bash
curl -fsSL https://raw.githubusercontent.com/Hapk0T/q1pro-resonance-monitor/main/install.sh | bash
```
с параметрами:
```bash
curl -fsSL https://raw.githubusercontent.com/Hapk0T/q1pro-resonance-monitor/main/install.sh | bash -s -- --printer 192.168.0.16 --port 8089
```

### Windows (PowerShell)

```powershell
irm https://raw.githubusercontent.com/Hapk0T/q1pro-resonance-monitor/main/install.ps1 | iex
```
или скачайте `install.bat` и запустите двойным кликом.

### Из клонированного репозитория

```bash
python install.py --printer 192.168.0.16
```

Установщик копирует `resonance_monitor.py` и создаёт `config.json` в:
- Linux/macOS: `~/.local/share/q1pro-resonance-monitor`
- Windows: `%LOCALAPPDATA%\q1pro-resonance-monitor`

Автозапуск: systemd user service (Linux) или ярлык в папке `Startup` (Windows). Отключить: `--no-service`.

## Запуск / управление

```bash
python install.py --status       # состояние
python install.py --stop         # остановить
python install.py --uninstall    # удалить
```

Ручной запуск:
```bash
python resonance_monitor.py --config <путь>/config.json
```

Открыть: **http://localhost:8089**

## Конфигурация

Профили принтеров (адрес, имя, SSH-пароль, порт, хостkey) хранятся в `printers.json` рядом со скриптом (права `600`, файл в `.gitignore`). Общие настройки — в `config.json` (см. `examples/config.example.json`):

| Ключ | По умолчанию | Описание |
|---|---|---|
| `port` | `8089` | локальный порт веб-страницы |
| `bind` | `0.0.0.0` | адрес прослушивания |
| `history` | рядом со скриптом | файл истории замеров |
| `profiles` | рядом со скриптом | путь к `printers.json` |

Ключи CLI: `--menu` (показать меню принтеров), `--profile NAME`, `--printer IP`, `--port`, `--no-menu`, `--ssh-command`, `--config`, `--profiles`.

Переменные окружения: `Q1PR_PROFILES`, `Q1PR_PRINTER`, `Q1PR_PORT`, `Q1PR_BIND`, `Q1PR_CONFIG`, `Q1PR_SSH_COMMAND`.

### Зачем нужен `ssh_command`

Klipper всегда пишет свежие `calibration_data_*.csv` в `/tmp` принтера, а Moonraker отдаёт только `printer_data/logs`. Без SSH страница всё равно показывает все рекомендации и таблицу подгонки из `klippy.log`, но **график PSD** для новых замеров появится только если настроить SSH:

- Windows (`plink`): `plink -ssh root@192.168.0.16 -pw PASSWORD -batch cat {path}`
- Linux (ключ): `ssh -o BatchMode=yes root@192.168.0.16 cat {path}`
- Linux (пароль + sshpass): `sshpass -p PASSWORD ssh root@192.168.0.16 cat {path}`

Пароли хранятся только в локальном `printers.json` (в `.gitignore`), в репозитории секретов нет.

## Как пользоваться для натяжки ремней

1. Откройте http://localhost:8089
2. Подтяните/выровняйте ремень
3. Нажмите компактную кнопку **«⚡ Калибровка»** в шапке страницы (или `M901` на принтере)
   - <b>Принтер начнёт двигаться и может шуметь — не запускайте, если рядом спят люди.</b>
   - Кнопка **«M114»** рядом тихо проверяет соединение без движения принтера.
   - Результат показывается коротким уведомлением в углу экрана.
4. Страница сама подхватит новый отчёт, покажет пики X/Y, энергию и дельту к прошлому замеру
5. Сравнивайте: цель — сблизить резонансы X/Y и снизить энергию/вибрации; `rotation_distance` на CoreXY менять не нужно

## Требования

Python 3.7+ (только стандартная библиотека). Доступ к Moonraker по HTTP с того же устройства, где запущен скрипт.
