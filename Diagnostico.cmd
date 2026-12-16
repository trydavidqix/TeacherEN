@echo off
setlocal
pushd "%~dp0" || exit /b 1
set "PYTHONUTF8=1"
if not exist ".venv\Scripts\python.exe" (
    echo ERRO - ambiente Python ausente. Execute Instalar.cmd
    popd
    exit /b 1
)
.venv\Scripts\python.exe diagnostico.py %*
set "RESULTADO=%errorlevel%"
popd
exit /b %RESULTADO%
