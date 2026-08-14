"""
Endpoints de health check del sistema.
"""

from fastapi import APIRouter
from loguru import logger

from app.services.ai_provider import get_ai_service
from app.services.vector_store import get_vector_store
from app.core.config import get_settings

router = APIRouter()


@router.get("/health", summary="Estado del sistema")
async def health_check():
    """Verifica el estado general del sistema y sus dependencias."""
    settings = get_settings()

    # Verificar proveedor de IA
    ai_service = get_ai_service()
    ai_status = await ai_service.health_check()

    # Verificar ChromaDB
    vector_store = get_vector_store()
    vector_stats = await vector_store.get_collection_stats()

    overall_ok = (
        ai_status.get("status") == "ok"
        and vector_stats.get("status") == "connected"
    )

    return {
        "status": "ok" if overall_ok else "degraded",
        "version": "1.0.0",
        "ai_provider": {
            "configured": settings.ai_provider,
            **ai_status,
        },
        "vector_store": vector_stats,
    }


@router.get("/health/ai", summary="Estado del proveedor de IA")
async def ai_health():
    """Verifica el estado del proveedor de IA configurado."""
    ai_service = get_ai_service()
    return await ai_service.health_check()
