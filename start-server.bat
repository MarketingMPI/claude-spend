@echo off
rem Sobe o Claude Spend em segundo plano. Resolve sozinho o python disponivel.
cd /d "%~dp0"

set "PYW="
for /d %%d in ("%LOCALAPPDATA%\hermes\tools\python-*") do if exist "%%d\pythonw.exe" set "PYW=%%d\pythonw.exe"
if not defined PYW if exist "%LOCALAPPDATA%\Programs\Python\Python313\pythonw.exe" set "PYW=%LOCALAPPDATA%\Programs\Python\Python313\pythonw.exe"
if not defined PYW set "PYW=pythonw.exe"

echo [%date% %time%] iniciando com %PYW% >> "%~dp0server.log"
"%PYW%" "%~dp0server.py" --port 8791 >> "%~dp0server.log" 2>&1
