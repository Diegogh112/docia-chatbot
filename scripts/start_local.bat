@echo off
REM ═══════════════════════════════════════════════════════════════════════════
REM start_local.bat - Inicia la aplicacion DocIA localmente en Windows
REM Abre el navegador automaticamente al terminar de iniciar
REM ═══════════════════════════════════════════════════════════════════════════

echo.
echo ╔══════════════════════════════════════════════════════╗
echo ║          DocIA - Inicio Local                        ║
echo ╚══════════════════════════════════════════════════════╝
echo.

REM Verificar entorno virtual
IF NOT EXIST "venv\Scripts\activate.bat" (
    echo ERROR: Entorno virtual no encontrado.
    echo Ejecuta primero: scripts\install_local.bat
    pause
    exit /b 1
)

REM Activar entorno virtual
call venv\Scripts\activate.bat

REM Verificar que Ollama este corriendo (no obligatorio si se usa Groq)
curl -s http://localhost:11434/api/tags > nul 2>&1
IF ERRORLEVEL 1 (
    echo Iniciando Ollama en background...
    start /B "" ollama serve
    timeout /t 3 /nobreak > nul
    echo OK
) ELSE (
    echo Ollama ya esta corriendo.
)
echo.

REM Crear directorios si no existen
IF NOT EXIST "uploads"   mkdir uploads
IF NOT EXIST "database"  mkdir database
IF NOT EXIST "vector_db" mkdir vector_db
IF NOT EXIST "logs"      mkdir logs

echo Iniciando backend FastAPI...
echo Accede a la aplicacion en: http://localhost:8080
echo Panel de admin en:         http://localhost:8080/admin
echo.
echo Presiona Ctrl+C para detener el servidor.
echo.

REM Abrir navegador despues de 3 segundos
timeout /t 3 /nobreak > nul
start http://localhost:8080

REM Iniciar servidor (bloquea la consola)
python main.py
