@echo off
rem Запуск монитора резонанса одним двойным кликом (без чёрного окна).
title Запуск Q1 Pro Resonance Monitor
set "APP=%LOCALAPPDATA%\q1pro-resonance-monitor"

if not exist "%APP%\resonance_monitor.py" (
  echo Монитор не установлен. Сначала запустите install.bat
  pause
  exit /b 1
)

start "" http://localhost:8089
pythonw "%APP%\resonance_monitor.py" --no-menu --profiles "%APP%\printers.json"
if errorlevel 1 (
  echo Не удалось запустить. Проверьте, что установлен Python 3.
  pause
  exit /b 1
)
