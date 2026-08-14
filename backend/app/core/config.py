"""
Configuración central de la aplicación.
Prioridad de configuración (mayor a menor):
  1. Variables de entorno (Railway, Render, producción)
  2. config/config.json (desarrollo local)
  3. Valores por defecto en código
"""

import json
import os
from functools import lru_cache
from pathlib import Path
from pydantic import BaseModel
from loguru import logger


class OllamaConfig(BaseModel):
    base_url: str = "http://localhost:11434"
    model: str = "qwen3"
    embedding_model: str = "nomic-embed-text"


class GroqConfig(BaseModel):
    api_key: str = ""
    model: str = "llama3-8b-8192"
    base_url: str = "https://api.groq.com/openai/v1"


class RAGConfig(BaseModel):
    top_k: int = 5
    chunk_size: int = 1000
    chunk_overlap: int = 200
    temperature: float = 0.1
    max_tokens: int = 2048


class AdminConfig(BaseModel):
    username: str = "admin"
    password: str = "admin1234"


class UploadConfig(BaseModel):
    max_file_size_mb: int = 50
    allowed_extensions: list[str] = [".pdf", ".docx"]


class ChromaDBConfig(BaseModel):
    # "embedded" = sin servidor (local + Railway/Render)
    # "http"     = servidor separado (Docker avanzado)
    mode: str = "embedded"
    host: str = "localhost"
    port: int = 8001
    collection_name: str = "documents"


class Settings(BaseModel):
    ai_provider: str = "ollama"
    ollama: OllamaConfig = OllamaConfig()
    groq: GroqConfig = GroqConfig()
    rag: RAGConfig = RAGConfig()
    admin: AdminConfig = AdminConfig()
    upload: UploadConfig = UploadConfig()
    chromadb: ChromaDBConfig = ChromaDBConfig()

    uploads_path: str = "./uploads"
    database_path: str = "./database/app.db"
    database_path_dir: str = "./database"
    vector_db_path: str = "./vector_db"
    logs_path: str = "./logs"
    log_level: str = "INFO"

    # URL pública del backend (usada por el frontend en producción)
    # Se setea automáticamente en Railway con RAILWAY_PUBLIC_DOMAIN
    public_url: str = ""


def _load_config() -> dict:
    """Carga config.json desde múltiples ubicaciones posibles."""
    search_paths = [
        os.path.join(os.path.dirname(__file__), "..", "..", "..", "config", "config.json"),
        "/app/config/config.json",
        "config/config.json",
        "../config/config.json",
    ]
    for path in search_paths:
        resolved = Path(path).resolve()
        if resolved.exists():
            logger.info(f"Configuración cargada desde: {resolved}")
            with open(resolved, "r", encoding="utf-8") as f:
                return json.load(f)

    logger.info("config.json no encontrado. Usando variables de entorno y valores por defecto.")
    return {}


def _apply_env_overrides(config: dict) -> dict:
    """
    Variables de entorno tienen prioridad absoluta sobre config.json.
    Esto permite configurar Railway/Render sin modificar archivos.
    """
    env_map = {
        "AI_PROVIDER":             ("ai_provider",),
        "OLLAMA_BASE_URL":         ("ollama", "base_url"),
        "OLLAMA_MODEL":            ("ollama", "model"),
        "OLLAMA_EMBEDDING_MODEL":  ("ollama", "embedding_model"),
        "GROQ_API_KEY":            ("groq", "api_key"),
        "GROQ_MODEL":              ("groq", "model"),
        "ADMIN_USERNAME":          ("admin", "username"),
        "ADMIN_PASSWORD":          ("admin", "password"),
        "CHROMADB_MODE":           ("chromadb", "mode"),
        "CHROMADB_HOST":           ("chromadb", "host"),
        "CHROMADB_PORT":           ("chromadb", "port"),
        "LOG_LEVEL":               ("log_level",),
    }
    for env_var, keys in env_map.items():
        value = os.environ.get(env_var)
        if value is not None:
            if len(keys) == 1:
                config[keys[0]] = value
            else:
                config.setdefault(keys[0], {})[keys[1]] = value
    return config


def _resolve_paths() -> dict:
    """
    Resuelve los paths de datos.
    En Railway/Render se usa /app/data/* (volumen persistente).
    En local se usa rutas relativas al directorio del proyecto.
    """
    # Railway provee RAILWAY_VOLUME_MOUNT_PATH cuando hay volumen adjunto
    volume = os.environ.get("RAILWAY_VOLUME_MOUNT_PATH", "")

    if volume:
        # Estamos en Railway con volumen persistente
        base = volume
        logger.info(f"Railway volume detectado: {base}")
    elif os.environ.get("RENDER"):
        # Estamos en Render (usa /opt/render/project/src por defecto)
        base = "/opt/render/project/data"
    else:
        # Local: relativo al directorio donde se ejecuta el proceso
        base = "."

    return {
        "uploads_path":      os.path.join(base, "uploads"),
        "database_path":     os.path.join(base, "database", "app.db"),
        "database_path_dir": os.path.join(base, "database"),
        "vector_db_path":    os.path.join(base, "vector_db"),
        "logs_path":         os.path.join(base, "logs"),
    }


def _get_public_url() -> str:
    """Detecta la URL pública del backend (para que el frontend sepa a dónde llamar)."""
    # Railway inyecta esto automáticamente
    domain = os.environ.get("RAILWAY_PUBLIC_DOMAIN", "")
    if domain:
        return f"https://{domain}"
    # Render
    render_url = os.environ.get("RENDER_EXTERNAL_URL", "")
    if render_url:
        return render_url
    # Variable manual
    return os.environ.get("PUBLIC_URL", "")


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    raw = _load_config()
    raw = _apply_env_overrides(raw)
    paths = _resolve_paths()

    # Sobreescribir paths con variables de entorno si están definidas
    if os.environ.get("UPLOADS_PATH"):
        paths["uploads_path"] = os.environ["UPLOADS_PATH"]
    if os.environ.get("DATABASE_PATH"):
        paths["database_path"] = os.environ["DATABASE_PATH"]
        paths["database_path_dir"] = os.path.dirname(os.environ["DATABASE_PATH"])
    if os.environ.get("VECTOR_DB_PATH"):
        paths["vector_db_path"] = os.environ["VECTOR_DB_PATH"]

    return Settings(
        ai_provider=raw.get("ai_provider", "ollama"),
        ollama=OllamaConfig(**raw.get("ollama", {})),
        groq=GroqConfig(**raw.get("groq", {})),
        rag=RAGConfig(**raw.get("rag", {})),
        admin=AdminConfig(**raw.get("admin", {})),
        upload=UploadConfig(**raw.get("upload", {})),
        chromadb=ChromaDBConfig(**raw.get("chromadb", {})),
        log_level=raw.get("logs", {}).get("level", os.environ.get("LOG_LEVEL", "INFO")),
        public_url=_get_public_url(),
        **paths,
    )


def reload_settings() -> Settings:
    get_settings.cache_clear()
    return get_settings()
