@echo off
REM ═══════════════════════════════════════════════════════════════════════════
REM install_local.bat - Instala dependencias para ejecutar el proyecto
REM                     en Windows sin Docker
REM Uso: scripts\install_local.bat
REM ═══════════════════════════════════════════════════════════════════════════

echo.
echo ╔══════════════════════════════════════════════════════╗
echo ║     DocIA - Instalacion Local (Windows)              ║
echo ╚══════════════════════════════════════════════════════╝
echo.

REM Verificar Python
python --version > nul 2>&1
IF ERRORLEVEL 1 (
    echo ERROR: Python no esta instalado.
    echo Descargalo desde: https://www.python.org/downloads/
    echo Asegurate de marcar "Add Python to PATH" durante la instalacion.
    pause
    exit /b 1
)

echo Python encontrado:
python --version
echo.

REM Crear entorno virtual si no existe
IF NOT EXIST "venv" (
    echo Creando entorno virtual...
    python -m venv venv
    echo OK - Entorno virtual creado.
) ELSE (
    echo Entorno virtual ya existe.
)
echo.

REM Activar entorno virtual e instalar dependencias
echo Instalando dependencias del backend...
call venv\Scripts\activate.bat
pip install --upgrade pip --quiet
pip install -r backend\requirements.txt
echo.
echo OK - Dependencias instaladas.
echo.

REM Crear directorios de datos
IF NOT EXIST "uploads"   mkdir uploads
IF NOT EXIST "database"  mkdir database
IF NOT EXIST "vector_db" mkdir vector_db
IF NOT EXIST "logs"      mkdir logs
echo OK - Directorios de datos creados.
echo.

echo ═══════════════════════════════════════════════════════
echo Instalacion completada.
echo.
echo Proximos pasos:
echo   1. Instala Ollama desde: https://ollama.com/download
echo   2. Descarga los modelos: scripts\download_models.bat
echo   3. Inicia la aplicacion: scripts\start_local.bat
echo.
pause
