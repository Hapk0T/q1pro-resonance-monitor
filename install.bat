@echo off
setlocal
set "RAW=https://raw.githubusercontent.com/Hapk0T/q1pro-resonance-monitor/refs/heads/main"
set "V=?v=2.0.0"
set "TMPDIR=%TEMP%\q1pr_install"
if not exist "%TMPDIR%" mkdir "%TMPDIR%"
echo Загрузка установщика с GitHub...
powershell -NoProfile -ExecutionPolicy Bypass -Command "$ErrorActionPreference='Stop'; Invoke-WebRequest '%RAW%/install.py%V%' -OutFile '%TMPDIR%\install.py'; Invoke-WebRequest '%RAW%/resonance_monitor.py%V%' -OutFile '%TMPDIR%\resonance_monitor.py'"
if errorlevel 1 (
  echo Не удалось загрузить файлы. Проверьте интернет-соединение.
  pause
  exit /b 1
)
python "%TMPDIR%\install.py" %*
set "RC=%ERRORLEVEL%"
rmdir /s /q "%TMPDIR%" 2>nul
if not "%RC%"=="0" pause
exit /b %RC%
