# Q1 Pro Resonance Monitor / Монитор резонанса Q1 Pro

[Русский](#русский) · [English](#english)

---

## Русский

Веб-страница для настройки ремней 3D-принтера Qidi Q1 Pro (подойдёт и для любого принтера с Klipper + Moonraker).

Она показывает в реальном времени результаты калибровки резонанса: частоты колебаний по осям X и Y, графики, рекомендованные параметры input shaper, историю замеров и сравнение замеров — чтобы было удобно подтягивать ремни и видеть результат сразу.

**Ничего не устанавливается на принтер.** Программа запускается на вашем компьютере и читает данные с принтера по локальной сети.

### Быстрый старт (без командной строки)

**Windows:**
1. Скачайте **[install.bat](https://raw.githubusercontent.com/Hapk0T/q1pro-resonance-monitor/refs/heads/main/install.bat)** (кнопка «Сохранить как»).
2. Дважды кликните по нему.
3. Ответьте на несколько вопросов:
   - **Адрес принтера** — IP на экране принтера в разделе «Сеть» (обычно `192.168.0.16`); Enter принимает значение по умолчанию.
   - **Название профиля** — любое, например `Q1 Pro`.
   - **SSH-пользователь** — `root` (по умолчанию).
   - **SSH-пароль** — Enter для заводского `makerbase`; если пароль другой, введите свой (символы скрыты).
   - **Отпечаток SSH-ключа** — для Q1 Pro уже подставлен, просто Enter.
   - **Порт веб-страницы** — `8089`, просто Enter.
4. Программа установится, добавится в автозапуск и сама откроет браузер.

**Linux / macOS:**
```bash
curl -fsSL https://raw.githubusercontent.com/Hapk0T/q1pro-resonance-monitor/refs/heads/main/install.sh | bash
```
Дальше ответьте на те же вопросы. Браузер откроется автоматически.

**Запуск вручную (Windows):** двойной клик по `start.bat` в папке установки открывает `http://localhost:8089` и запускает монитор без консольного окна.

### Что на странице

- **Карточки «Ось X» и «Ось Y»:**
  - «Klipper live» — реально работающие сейчас параметры шейпера;
  - «Рекомендовано» — что предложил последний замер;
  - «Пик резонанса» и «Энергия 20–110 Гц» с дельтой к предыдущему замеру;
  - график PSD: текущий замер, предыдущий (светлый пунктир), кривые отклика всех шейперов разного цвета и зелёная линия активной частоты;
  - под графиком — кнопки шейперов: **клик по шейперу чтобы выделить** (можно несколько, выбор сохраняется);
  - таблица «Подгонка шейперов» с частотами, вибрациями, сглаживанием и остаточной вибрацией.
- **Сравнение замеров (наложение осей X и Y):** отдельный график с тремя уровнями акцента — самый свежий замер (толстая сплошная), предыдущий (пунктир), выбранные виды шейперов (тонкие линии, свежий ярче предыдущего). Показывается, когда отмечено **2 и более** замеров; при 0 или 1 выбранном блок скрывается. Отмеченные замеры можно убирать кликом по их кнопкам в блоке сравнения; оси и виды шейперов переключаются там же.
- **История калибровок:** **одна строка на замер** (значения X и Y вместе), у каждого замера свой индивидуальный чекбокс для сравнения; **клик по строке открывает замер** в отдельном окне с графиком, переключением осей, таблицей шейперов и метриками.
- Страница обновляется сама каждые 1.5 секунды.

### Натяжка ремней

1. Откройте страницу монитора.
2. Подтяните / выровняйте ремень.
3. Нажмите **«⚡ Калибровка»** в шапке и подтвердите. Принтер выполнит гомминг и вибрационный замер — он движется и шумит, запускайте, когда это уместно.
4. Дождитесь окончания (1–3 минуты): новые данные и дельты появятся сами, график сравнения подхватит новый замер автоматически.
5. Сравнивайте пики и энергию, повторяйте при необходимости.

Кнопка **«Проверка связи (M114)»** тихо проверяет соединение без движения принтера.

**Для CoreXY (Q1 Pro):** не меняйте `rotation_distance` ради калибровки — оба значения должны оставаться `39.88`. Размер деталей корректируется в слайсере (усадка материала / масштаб XY).

### Несколько принтеров, обновление и удаление

При запуске показывается меню выбора сохранённых принтеров (`A` — добавить, `E` — сменить пароль, `D` — удалить, `0` — выход). Последний выбранный используется при автозапуске.

Чтобы **обновить**, снова запустите `install.bat` (или команду установки): установщик остановит старый процесс, перенесёт профили и историю, заменит файлы и уберёт старые копии, временные папки и лишние записи автозапуска. Git-репозиторий с исходниками и сам Python не затрагиваются.

Чтобы **удалить**: скачайте `install.py` и выполните `python install.py --uninstall` (Linux/macOS: `python3 install.py --uninstall`).

Файлы хранятся в `%LOCALAPPDATA%\q1pro-resonance-monitor\` (Windows) или `~/.local/share/q1pro-resonance-monitor/` (Linux/macOS): `printers.json` (профили и пароли, права 600), `config.json`, `resonance_history.json`.

Зачем нужен SSH: Klipper пишет свежие `calibration_data_*.csv` в `/tmp` принтера, а Moonraker отдаёт только папку логов. С SSH монитор забирает эти файлы и строит точные графики PSD. Пароль хранится только локально и не отправляется в интернет.

### Требования и структура

Python 3.7+ (только стандартная библиотека), принтер и компьютер в одной сети, доступ к Moonraker (порт 7125).

- `resonance_monitor.py` — веб-монитор, парсеры, сравнение, меню профилей;
- `install.py` — установка / обновление / удаление;
- `install.bat`, `install.ps1`, `install.sh` — загрузчики установщика;
- `start.bat` — быстрый запуск на Windows;
- `examples/config.example.json` — пример конфигурации.

Альтернативная установка из терминала:

```powershell
# Windows PowerShell
irm https://raw.githubusercontent.com/Hapk0T/q1pro-resonance-monitor/refs/heads/main/install.ps1 | iex
```
```bash
# Linux / macOS
curl -fsSL https://raw.githubusercontent.com/Hapk0T/q1pro-resonance-monitor/refs/heads/main/install.sh | bash
```
```bash
# Любая ОС с Python 3
python -c "import urllib.request,exec;exec(urllib.request.urlopen('https://raw.githubusercontent.com/Hapk0T/q1pro-resonance-monitor/refs/heads/main/install.py').read())"
```

Ключи: `--printer IP`, `--ssh-pass ПАРОЛЬ`, `--port 8089`, `--no-service`, `--no-menu`, `--menu`, `--status`, `--stop`, `--uninstall`.

---

## English

A live web page for tuning CoreXY belts on a Qidi Q1 Pro (works with any Klipper + Moonraker printer).

It shows resonance calibration results in real time: X/Y resonance peaks, PSD charts, recommended input shaper parameters, calibration history and an overlay comparison — so belt tension adjustments can be evaluated immediately.

**Nothing is installed or written on the printer.** The program runs on your computer and reads data from the printer over your LAN.

### Quick start (no command line)

**Windows:**
1. Download **[install.bat](https://raw.githubusercontent.com/Hapk0T/q1pro-resonance-monitor/refs/heads/main/install.bat)** ("Save as", don't run directly from the browser).
2. Double-click it.
3. Answer a few questions:
   - **Printer address** — the IP shown on the printer's Network screen (usually `192.168.0.16`); Enter accepts the default.
   - **Profile name** — any name, e.g. `Q1 Pro`.
   - **SSH user** — `root` (default).
   - **SSH password** — Enter for the factory default `makerbase`; type your own if different (hidden input).
   - **SSH host key fingerprint** — prefilled for Q1 Pro, just press Enter.
   - **Local web port** — `8089`, just press Enter.
4. It installs, enables autostart and opens the browser automatically.

**Linux / macOS:**
```bash
curl -fsSL https://raw.githubusercontent.com/Hapk0T/q1pro-resonance-monitor/refs/heads/main/install.sh | bash
```

**Manual launch (Windows):** double-click `start.bat` in the install folder to open `http://localhost:8089` without a console window.

### What you get

- **Axis X and Axis Y cards:**
  - "Klipper live" — shaper parameters currently active on the printer;
  - "Recommended" — result of the latest calibration;
  - "Resonance peak" and "Energy 20–110 Hz" with deltas vs the previous run;
  - PSD chart: latest measurement, previous one (light dashed line), colored shaper response curves and a green line at the active shaper frequency;
  - shaper buttons below the chart: **click a shaper to highlight it** (multiple selection, saved in browser);
  - "Fitted shapers" table with frequencies, vibrations, smoothing and residual vibration.
- **Measurement comparison (X and Y overlay):** a separate chart with a 3-level accent hierarchy — newest measurement (thick solid), previous measurement (dashed), selected shaper types (thin lines, newest brighter). Shown when **2 or more** measurements are checked; hidden when 0 or 1 is selected. Click a selected measurement chip in the comparison block to remove it; axes and shaper types are toggled there too.
- **Calibration history:** **one row per measurement** (X and Y values together), with its own individual checkbox for comparison; **click any row to open that measurement** in a detail dialog with its chart, axis tabs, shaper table and metrics.
- The page refreshes itself every 1.5 seconds.

### Belt tuning workflow

1. Open the monitor page.
2. Tighten / even out a belt.
3. Click **"⚡ Калибровка"** in the header and confirm. The printer homes and runs a vibration sweep — it moves and makes noise, so run it when appropriate.
4. Wait 1–3 minutes: new numbers, deltas and the comparison chart update automatically.
5. Compare peaks and energy; repeat as needed.

**"Проверка связи (M114)"** silently verifies the connection without moving the printer.

**For CoreXY (Q1 Pro):** do not change `rotation_distance` for calibration — both values must stay `39.88`. Adjust part dimensions in the slicer (material shrinkage / XY scale).

### Multiple printers, updates and removal

A numbered menu lets you pick between saved printers on each launch (`A` add, `E` change password, `D` delete, `0` exit). The last selected profile is used for autostart.

To **update**, run `install.bat` (or the install command) again: it stops the old process, migrates profiles and history, replaces the files and removes stale copies, temp folders and old autostart entries. Your git source checkout and Python itself are never touched.

To **uninstall**, download `install.py` and run `python install.py --uninstall` (Linux/macOS: `python3 install.py --uninstall`).

Data lives in `%LOCALAPPDATA%\q1pro-resonance-monitor\` (Windows) or `~/.local/share/q1pro-resonance-monitor/` (Linux/macOS): `printers.json` (profiles/passwords, mode 600), `config.json`, `resonance_history.json`.

Why SSH is needed: Klipper writes fresh `calibration_data_*.csv` files to `/tmp` on the printer, while Moonraker exposes only `printer_data/logs`. With SSH configured, the monitor fetches those CSVs and draws exact PSD charts. Passwords are stored only locally and never sent anywhere.

### Requirements and layout

Python 3.7+ (standard library only), printer and computer on the same LAN, Moonraker reachable (port 7125).

- `resonance_monitor.py` — web monitor, parsers, comparison, profile menu;
- `install.py` — install / update / uninstall;
- `install.bat`, `install.ps1`, `install.sh` — one-line installers;
- `start.bat` — quick Windows launcher;
- `examples/config.example.json` — sample config.

Alternative one-command install:

```powershell
# Windows PowerShell
irm https://raw.githubusercontent.com/Hapk0T/q1pro-resonance-monitor/refs/heads/main/install.ps1 | iex
```
```bash
# Linux / macOS
curl -fsSL https://raw.githubusercontent.com/Hapk0T/q1pro-resonance-monitor/refs/heads/main/install.sh | bash
```
```bash
# Any OS with Python 3
python -c "import urllib.request,exec;exec(urllib.request.urlopen('https://raw.githubusercontent.com/Hapk0T/q1pro-resonance-monitor/refs/heads/main/install.py').read())"
```

Options: `--printer IP`, `--ssh-pass PASSWORD`, `--port 8089`, `--no-service`, `--no-menu`, `--menu`, `--status`, `--stop`, `--uninstall`.
