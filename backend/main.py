"""
RAG Chatbot - Main Application Entry Point
Plataforma de consulta de documentación interna basada en IA
"""

import os
from contextlib import asynccontextmanager
from loguru import logger

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from fastapi.responses import FileResponse, JSONResponse

from app.core.config import get_settings
from app.core.database import init_db
from app.core.logging_config import setup_logging
from app.api.routes import chat, documents, admin, health


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Gestión del ciclo de vida de la aplicación."""
    settings = get_settings()
    setup_logging(settings.logs_path, settings.log_level)
    logger.info("Iniciando RAG Chatbot...")
    logger.info(f"Proveedor IA: {settings.ai_provider}")
    logger.info(f"ChromaDB modo: {settings.chromadb.mode}")
    if settings.public_url:
        logger.info(f"URL pública: {settings.public_url}")

    # Crear directorios de datos necesarios
    for path in [
        settings.uploads_path,
        settings.database_path_dir,
        settings.logs_path,
        settings.vector_db_path,
    ]:
        os.makedirs(path, exist_ok=True)

    await init_db()
    logger.info("Base de datos inicializada.")
    yield
    logger.info("Cerrando RAG Chatbot...")


def create_app() -> FastAPI:
    settings = get_settings()

    app = FastAPI(
        title="RAG Chatbot - Documentación Interna",
        description="Plataforma de consulta inteligente de documentación organizacional",
        version="1.0.0",
        lifespan=lifespan,
        docs_url="/api/docs",
        redoc_url="/api/redoc",
    )

    # CORS — permite llamadas desde el frontend en Vercel/Netlify
    allowed_origins = ["*"]
    cors_origins = os.environ.get("CORS_ORIGINS", "")
    if cors_origins:
        allowed_origins = [o.strip() for o in cors_origins.split(",")]

    app.add_middleware(
        CORSMiddleware,
        allow_origins=allowed_origins,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    # Rutas API
    app.include_router(health.router,     prefix="/api",           tags=["health"])
    app.include_router(chat.router,       prefix="/api/chat",      tags=["chat"])
    app.include_router(documents.router,  prefix="/api/documents", tags=["documents"])
    app.include_router(admin.router,      prefix="/api/admin",     tags=["admin"])

    # Endpoint que el frontend usa para saber la URL del backend en producción
    @app.get("/api/config/public")
    async def public_config():
        s = get_settings()
        return JSONResponse({
            "api_url": s.public_url or "",
            "ai_provider": s.ai_provider,
        })

    # Servir frontend estático (solo en modo local)
    frontend_path = os.path.join(os.path.dirname(__file__), "..", "frontend")
    if os.path.exists(frontend_path):
        app.mount("/static", StaticFiles(directory=frontend_path), name="static")

        @app.get("/")
        async def serve_index():
            return FileResponse(os.path.join(frontend_path, "index.html"))

        @app.get("/admin")
        async def serve_admin():
            return FileResponse(os.path.join(frontend_path, "admin.html"))

    return app


app = create_app()

if __name__ == "__main__":
    import uvicorn
    port = int(os.environ.get("PORT", 8080))
    uvicorn.run("main:app", host="0.0.0.0", port=port, reload=False)
