@echo off
setlocal
set "QT_PY=%SCI_FIG_QT_PYTHON%"
if not defined QT_PY if exist "%~dp0.venv\Scripts\pythonw.exe" set "QT_PY=%~dp0.venv\Scripts\pythonw.exe"
if not defined QT_PY if exist "%~dp0..\..\runtime\p2-qt\Scripts\pythonw.exe" set "QT_PY=%~dp0..\..\runtime\p2-qt\Scripts\pythonw.exe"
if not defined QT_PY set "QT_PY=%~dp0..\..\runtime\p25-clean-desktop\Scripts\pythonw.exe"
if not exist "%QT_PY%" (
  echo Set SCI_FIG_QT_PYTHON to the PySide6 interpreter. See desktop\README.md
  pause
  exit /b 1
)
start "" "%QT_PY%" -I -X utf8 -c "import sys,runpy;sys.path.insert(0,sys.argv[1]);runpy.run_module('studio',run_name='__main__')" "%~dp0desktop"
