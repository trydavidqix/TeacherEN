@echo off
setlocal
pushd "%~dp0" || exit /b 1
set "PYTHONUTF8=1"
if exist .venv\Scripts\python.exe (
    .venv\Scripts\python.exe testar_voz.py
) else (
    echo Execute Instalar.cmd primeiro.
)
popd
pause
