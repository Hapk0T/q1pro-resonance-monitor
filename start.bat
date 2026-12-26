@echo off
rem Запуск монитора резонанса двойным кликом (без консоли после запуска).
set "APP=%LOCALAPPDATA%\q1pro-resonance-monitor"

if not exist "%APP%\resonance_monitor.py" (
  echo Монитор не установлен. Сначала запустите install.bat
  exit /b 1
)

start "" /b pythonw "%APP%\resonance_monitor.py" --no-menu --profiles "%APP%\printers.json" >nul 2>&1
start "" http://localhost:8089
