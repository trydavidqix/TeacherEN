@echo off
setlocal
pushd "%~dp0" || exit /b 1
git pull --ff-only || goto falha
if "%~1"=="" if exist ".venv\Lib\site-packages\torchaudio" goto completa
call Instalar.cmd %* || goto falha
goto fim
:completa
call Instalar.cmd --acustica || goto falha
:fim
popd
exit /b 0
:falha
echo Nao foi possivel concluir a atualizacao. Confira a mensagem acima.
popd
exit /b 1
