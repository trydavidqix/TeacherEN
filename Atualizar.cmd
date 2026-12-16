@echo off
setlocal
pushd "%~dp0" || exit /b 1
set "PYTHONUTF8=1"
if exist "data\teacheren.sqlite3" (
    if not exist ".venv\Scripts\python.exe" goto falha
    .venv\Scripts\python.exe aula.py backup || goto falha
)
git pull --ff-only || goto falha
call Instalar.cmd %* || goto falha
:fim
popd
exit /b 0
:falha
echo Nao foi possivel concluir a atualizacao. Confira a mensagem acima.
popd
exit /b 1
