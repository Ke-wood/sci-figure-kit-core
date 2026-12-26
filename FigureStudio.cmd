@echo off
setlocal
if not defined SCI_FIG_ROOT set "SCI_FIG_ROOT=D:\app"
set "FIGPY=%SCI_FIG_ROOT%\envs\figkit\Scripts\pythonw.exe"
if not exist "%FIGPY%" (
  echo Set SCI_FIG_ROOT to the installation folder or run scripts\studio.py with figkit.
  pause
  exit /b 1
)
start "" "%FIGPY%" -X utf8 "%~dp0scripts\studio.py"
