@echo off
setlocal
pushd "%~dp0" || exit /b 1
set "PYTHONUTF8=1"
set "UV_PROJECT_ENVIRONMENT=.venv"
set "UV_PYTHON_INSTALL_DIR=%CD%\.bootstrap\python"
set "UV=.bootstrap\uv-0.13.9.data\scripts\uv.exe"
set "EXTRA="
set "PIPER="
set "MODELOS="
if exist ".bootstrap\acustica" set "EXTRA=--extra acustica"
if exist ".venv\Lib\site-packages\torchaudio" set "EXTRA=--extra acustica"
if exist ".bootstrap\piper" set "PIPER=--extra voz-local"
if exist ".venv\Lib\site-packages\piper_tts" set "PIPER=--extra voz-local"
:opcoes
if "%~1"=="" goto iniciar
if /I "%~1"=="--acustica" (
    set "EXTRA=--extra acustica"
) else if /I "%~1"=="--voz-local" (
    set "PIPER=--extra voz-local"
) else if /I "%~1"=="--sem-modelo" (
    set "MODELOS=--sem-modelo"
) else goto uso
shift
goto opcoes

:iniciar
echo [1/4] Preparando uv local para Windows x64...
if exist "%UV%" goto sincronizar
if not exist ".bootstrap" mkdir ".bootstrap" || goto falha
powershell.exe -NoProfile -NonInteractive -Command "$ErrorActionPreference='Stop'; $ProgressPreference='SilentlyContinue'; $file='.bootstrap\uv.zip'; [Net.ServicePointManager]::SecurityProtocol=[Net.SecurityProtocolType]::Tls12; Invoke-WebRequest -UseBasicParsing -Uri 'https://files.pythonhosted.org/packages/dd/ef/ceeabf3631117f7354787d9fb1ffe943899e59ed4b887a696ed547e47e76/uv-0.13.9-py3-none-win_amd64.whl' -OutFile $file; if ((Get-FileHash -LiteralPath $file -Algorithm SHA256).Hash -ne '6a44b2ed8111d2f60d2b92627c5dccda3f7ed7570b18ce115e569cd68c28246b') { throw 'SHA-256 do uv invalido' }; Expand-Archive -LiteralPath $file -DestinationPath '.bootstrap' -Force; Remove-Item -LiteralPath $file" || goto falha

:sincronizar
echo [2/4] Sincronizando Python 3.12 e dependencias de uv.lock...
"%UV%" sync --locked --managed-python --python 3.12 %EXTRA% %PIPER% || goto falha
if defined EXTRA (
    echo acustica> .bootstrap\acustica
    set "EXTRA=--acustica"
)
if defined PIPER (
    echo piper> .bootstrap\piper
    set "PIPER=--voz-local"
)
echo [3/4] Testando memoria, audio e servidor MCP com dados temporarios...
.venv\Scripts\python.exe -m unittest discover -s tests -q || goto falha
echo [4/4] Configurando TeacherEN...
.venv\Scripts\python.exe preparar.py %EXTRA% %PIPER% %MODELOS% || goto falha
echo Pronto. Abra esta pasta no Codex local ou execute Praticar.cmd.
popd
exit /b 0

:uso
echo Uso: Instalar.cmd [--sem-modelo] [--acustica] [--voz-local]
:falha
echo Nao foi possivel concluir a instalacao. Confira o erro acima e consulte README.md.
popd
exit /b 1
