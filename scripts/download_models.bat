@echo off
REM ═══════════════════════════════════════════════════════════════════════════
REM download_models.bat - Descarga modelos de Ollama
REM Requiere que Ollama este instalado y corriendo
REM ═══════════════════════════════════════════════════════════════════════════

echo.
echo ╔══════════════════════════════════════════════════════╗
echo ║     DocIA - Descarga de Modelos Ollama               ║
echo ╚══════════════════════════════════════════════════════╝
echo.

REM Verificar Ollama
ollama --version > nul 2>&1
IF ERRORLEVEL 1 (
    echo ERROR: Ollama no esta instalado o no esta en el PATH.
    echo Descargalo desde: https://ollama.com/download
    pause
    exit /b 1
)

echo Ollama encontrado.
echo.

REM Verificar que el servicio Ollama este corriendo
curl -s http://localhost:11434/api/tags > nul 2>&1
IF ERRORLEVEL 1 (
    echo Iniciando servicio Ollama...
    start /B ollama serve
    timeout /t 5 /nobreak > nul
)

echo Descargando modelo de embeddings: nomic-embed-text
echo (Este modelo es OBLIGATORIO para que el sistema funcione)
ollama pull nomic-embed-text
IF ERRORLEVEL 1 (
    echo ERROR descargando nomic-embed-text
    pause
    exit /b 1
)
echo OK - nomic-embed-text listo.
echo.

echo Descargando modelo de chat: qwen3
echo (Puede tardar 10-30 minutos segun tu conexion, ~4GB)
ollama pull qwen3
IF ERRORLEVEL 1 (
    echo.
    echo qwen3 fallo. Intentando con mistral (mas ligero ~4GB)...
    ollama pull mistral
)
echo.

echo Modelos disponibles:
ollama list
echo.
echo ═══════════════════════════════════════════════════════
echo Descarga completada.
echo Ahora puedes iniciar la aplicacion con: scripts\start_local.bat
echo.
pause
