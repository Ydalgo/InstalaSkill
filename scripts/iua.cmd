@echo off
setlocal
pwsh -NoProfile -ExecutionPolicy Bypass -File "%~dp0iua.ps1" %*
exit /b %ERRORLEVEL%
