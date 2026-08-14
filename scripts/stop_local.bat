@echo off
REM Detiene los procesos de la aplicacion
echo Deteniendo DocIA...
taskkill /F /IM python.exe /T > nul 2>&1
taskkill /F /IM uvicorn.exe /T > nul 2>&1
echo OK - Aplicacion detenida.
pause
