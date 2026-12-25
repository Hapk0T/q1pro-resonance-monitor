@echo off
setlocal
set "DIR=%LOCALAPPDATA%\q1pro-resonance-monitor"
if not "%Q1PR_DIR%"=="" set "DIR=%Q1PR_DIR%"
python "%~dp0install.py" --dir "%DIR%" %*
if errorlevel 1 pause
