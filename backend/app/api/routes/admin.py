"""
Endpoints de administración: autenticación, configuración y estado del sistema.
"""

import json
import os
from pathlib import Path

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel
from loguru import logger

from app.core.security import authenticate_admin, create_access_token, get_current_admin
from app.core.config import get_settings, reload_settings
from app.services.ai_provider import OllamaProvider

router = APIRouter()


# ─── Schemas ─────────────────────────────────────────────────────────────────

class LoginRequest(BaseModel):
    username: str
    password: str


class ConfigUpdateRequest(BaseModel):
    ai_provider: str = None          # "ollama" o "groq"
    ollama_model: str = None
    groq_api_key: str = None
    groq_model: str = None
    top_k: int = None
    temperature: float = None
    max_tokens: int = None


# ─── Endpoints ───────────────────────────────────────────────────────────────

@router.post("/login", summary="Login de administrador")
async def login(request: LoginRequest):
    """
    Autentica al administrador y retorna un token JWT.
    Las credenciales se validan contra config.json.
    """
    if not authenticate_admin(request.username, request.password):
        logger.warning(f"Intento de login fallido para usuario: {request.username}")
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Credenciales incorrectas",
        )

    token = create_access_token({"sub": request.username, "role": "admin"})
    logger.info(f"Login exitoso: {request.username}")

    return {
        "access_token": token,
        "token_type": "bearer",
        "message": "Login exitoso",
    }


@router.get("/me", summary="Información del administrador actual")
async def get_me(admin: dict = Depends(get_current_admin)):
    """Retorna información del administrador autenticado."""
    return {
        "username": admin.get("sub"),
        "role": admin.get("role"),
    }


@router.get("/config", summary="Obtener configuración actual")
async def get_config(_admin: dict = Depends(get_current_admin)):
    """Retorna la configuración actual del sistema (sin datos sensibles)."""
    settings = get_settings()
    return {
        "ai_provider": settings.ai_provider,
        "ollama": {
            "base_url": settings.ollama.base_url,
            "model": settings.ollama.model,
            "embedding_model": settings.ollama.embedding_model,
        },
        "groq": {
            "model": settings.groq.model,
            "api_key_configured": bool(settings.groq.api_key),
            # No retornar la API key completa
            "api_key_preview": (
                f"{settings.groq.api_key[:8]}..." if settings.groq.api_key else ""
            ),
        },
        "rag": {
            "top_k": settings.rag.top_k,
            "chunk_size": settings.rag.chunk_size,
            "chunk_overlap": settings.rag.chunk_overlap,
            "temperature": settings.rag.temperature,
            "max_tokens": settings.rag.max_tokens,
        },
        "upload": {
            "max_file_size_mb": settings.upload.max_file_size_mb,
            "allowed_extensions": settings.upload.allowed_extensions,
        },
    }


@router.put("/config", summary="Actualizar configuración")
async def update_config(
    request: ConfigUpdateRequest,
    _admin: dict = Depends(get_current_admin),
):
    """
    Actualiza la configuración del sistema en config.json.
    Los cambios tienen efecto inmediato.
    """
    # Buscar ruta del config.json
    config_paths = [
        "/app/config/config.json",
        os.path.join(
            os.path.dirname(__file__), "..", "..", "..", "..", "config", "config.json"
        ),
        "config/config.json",
    ]

    config_path = None
    for path in config_paths:
        resolved = Path(path).resolve()
        if resolved.exists():
            config_path = resolved
            break

    if not config_path:
        raise HTTPException(status_code=500, detail="Archivo de configuración no encontrado.")

    # Leer configuración actual
    with open(config_path, "r", encoding="utf-8") as f:
        config = json.load(f)

    # Aplicar cambios
    if request.ai_provider is not None:
        if request.ai_provider not in ("ollama", "groq"):
            raise HTTPException(status_code=400, detail="Proveedor inválido. Use 'ollama' o 'groq'.")
        config["ai_provider"] = request.ai_provider

    if request.ollama_model is not None:
        config.setdefault("ollama", {})["model"] = request.ollama_model

    if request.groq_api_key is not None:
        config.setdefault("groq", {})["api_key"] = request.groq_api_key

    if request.groq_model is not None:
        config.setdefault("groq", {})["model"] = request.groq_model

    if request.top_k is not None:
        if not (1 <= request.top_k <= 20):
            raise HTTPException(status_code=400, detail="top_k debe estar entre 1 y 20.")
        config.setdefault("rag", {})["top_k"] = request.top_k

    if request.temperature is not None:
        if not (0.0 <= request.temperature <= 2.0):
            raise HTTPException(status_code=400, detail="temperature debe estar entre 0.0 y 2.0.")
        config.setdefault("rag", {})["temperature"] = request.temperature

    if request.max_tokens is not None:
        if not (256 <= request.max_tokens <= 8192):
            raise HTTPException(status_code=400, detail="max_tokens debe estar entre 256 y 8192.")
        config.setdefault("rag", {})["max_tokens"] = request.max_tokens

    # Guardar configuración actualizada
    with open(config_path, "w", encoding="utf-8") as f:
        json.dump(config, f, indent=2, ensure_ascii=False)

    # Recargar configuración en memoria
    reload_settings()

    logger.info(f"Configuración actualizada por administrador.")
    return {"message": "Configuración actualizada correctamente."}


@router.get("/ollama/models", summary="Listar modelos de Ollama")
async def list_ollama_models(_admin: dict = Depends(get_current_admin)):
    """Lista los modelos disponibles en el servidor Ollama."""
    provider = OllamaProvider()
    models = await provider.list_models()
    return {"models": models}


@router.get("/system/info", summary="Información del sistema")
async def system_info(_admin: dict = Depends(get_current_admin)):
    """Retorna información general del sistema para el panel de administración."""
    import platform
    import psutil
    import sys

    try:
        cpu_percent = psutil.cpu_percent(interval=0.1)
        memory = psutil.virtual_memory()
        disk = psutil.disk_usage("/")
        sys_info = {
            "cpu_percent": cpu_percent,
            "memory_total_gb": round(memory.total / (1024 ** 3), 2),
            "memory_used_gb": round(memory.used / (1024 ** 3), 2),
            "memory_percent": memory.percent,
            "disk_total_gb": round(disk.total / (1024 ** 3), 2),
            "disk_used_gb": round(disk.used / (1024 ** 3), 2),
            "disk_percent": disk.percent,
        }
    except Exception:
        sys_info = {"note": "psutil no disponible"}

    return {
        "platform": platform.system(),
        "python_version": sys.version,
        "system": sys_info,
    }
