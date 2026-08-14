"""
Configuración del sistema de logs con Loguru.
"""

import sys
import os
from loguru import logger


def setup_logging(logs_path: str, level: str = "INFO") -> None:
    """
    Configura Loguru para escribir a consola y a archivo rotativo.
    
    Args:
        logs_path: Directorio donde se guardarán los archivos de log.
        level: Nivel de log (DEBUG, INFO, WARNING, ERROR).
    """
    # Eliminar el handler por defecto
    logger.remove()

    # Handler de consola con colores
    logger.add(
        sys.stdout,
        level=level,
        format=(
            "<green>{time:YYYY-MM-DD HH:mm:ss}</green> | "
            "<level>{level: <8}</level> | "
            "<cyan>{name}</cyan>:<cyan>{function}</cyan>:<cyan>{line}</cyan> - "
            "<level>{message}</level>"
        ),
        colorize=True,
    )

    # Handler de archivo rotativo
    os.makedirs(logs_path, exist_ok=True)
    logger.add(
        os.path.join(logs_path, "app_{time:YYYY-MM-DD}.log"),
        level=level,
        format="{time:YYYY-MM-DD HH:mm:ss} | {level: <8} | {name}:{function}:{line} - {message}",
        rotation="00:00",        # Rotar a medianoche
        retention="30 days",     # Retener 30 días
        compression="zip",       # Comprimir archivos viejos
        encoding="utf-8",
    )

    # Archivo separado para errores
    logger.add(
        os.path.join(logs_path, "errors_{time:YYYY-MM-DD}.log"),
        level="ERROR",
        format="{time:YYYY-MM-DD HH:mm:ss} | {level: <8} | {name}:{function}:{line} - {message}\n{exception}",
        rotation="00:00",
        retention="90 days",
        compression="zip",
        encoding="utf-8",
    )

    logger.info(f"Sistema de logging inicializado. Nivel: {level}. Directorio: {logs_path}")
