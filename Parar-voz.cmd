@echo off
setlocal
pushd "%~dp0" || exit /b 1
if not exist ".bootstrap" mkdir ".bootstrap"
echo parar> .bootstrap\parar
popd
