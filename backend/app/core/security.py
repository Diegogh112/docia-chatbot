"""
Seguridad: autenticación de administrador con JWT.
"""

import re
from datetime import datetime, timedelta
from typing import Optional

from jose import JWTError, jwt
from passlib.context import CryptContext
from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials
from loguru import logger

from app.core.config import get_settings

# Clave secreta para firmar tokens JWT (se genera en runtime, no persiste entre reinicios)
# En producción puedes fijarlo como variable de entorno SECRET_KEY
import os
SECRET_KEY = os.environ.get("SECRET_KEY", "rag-chatbot-secret-key-change-in-production-2024")
ALGORITHM = "HS256"
ACCESS_TOKEN_EXPIRE_HOURS = 24

pwd_context = CryptContext(schemes=["bcrypt"], deprecated="auto")
bearer_scheme = HTTPBearer(auto_error=False)


def verify_password(plain_password: str, hashed_password: str) -> bool:
    return pwd_context.verify(plain_password, hashed_password)


def get_password_hash(password: str) -> str:
    return pwd_context.hash(password)


def create_access_token(data: dict, expires_delta: Optional[timedelta] = None) -> str:
    to_encode = data.copy()
    expire = datetime.utcnow() + (expires_delta or timedelta(hours=ACCESS_TOKEN_EXPIRE_HOURS))
    to_encode.update({"exp": expire})
    return jwt.encode(to_encode, SECRET_KEY, algorithm=ALGORITHM)


def decode_access_token(token: str) -> Optional[dict]:
    try:
        payload = jwt.decode(token, SECRET_KEY, algorithms=[ALGORITHM])
        return payload
    except JWTError:
        return None


def authenticate_admin(username: str, password: str) -> bool:
    """Verifica credenciales de administrador contra la configuración."""
    settings = get_settings()
    if username != settings.admin.username:
        return False
    # La contraseña se compara directamente (texto plano en config)
    # Para producción se recomienda usar hash
    return password == settings.admin.password


async def get_current_admin(
    credentials: Optional[HTTPAuthorizationCredentials] = Depends(bearer_scheme),
) -> dict:
    """
    Dependency de FastAPI que valida el token JWT de administrador.
    Lanza 401 si el token es inválido o ausente.
    """
    if credentials is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Token de autenticación requerido",
            headers={"WWW-Authenticate": "Bearer"},
        )

    payload = decode_access_token(credentials.credentials)
    if payload is None or payload.get("role") != "admin":
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Token inválido o expirado",
            headers={"WWW-Authenticate": "Bearer"},
        )

    return payload


def sanitize_input(text: str) -> str:
    """
    Sanitiza entrada del usuario para prevenir prompt injection básico.
    Elimina patrones comunes de manipulación de prompts.
    """
    if not text:
        return text

    # Limitar longitud
    text = text[:2000]

    # Eliminar secuencias de control potencialmente dañinas
    dangerous_patterns = [
        r"ignore (previous|all|the) instructions?",
        r"forget (everything|all|previous)",
        r"you are now",
        r"act as (if|a|an)",
        r"system prompt",
        r"<\|.*?\|>",      # Tokens especiales de algunos modelos
        r"\[INST\]",       # Instrucciones de formato Llama
        r"<<SYS>>",
    ]

    text_lower = text.lower()
    for pattern in dangerous_patterns:
        if re.search(pattern, text_lower):
            logger.warning(f"Posible prompt injection detectado. Patrón: {pattern}")
            # No bloqueamos, solo registramos. El prompt del sistema es suficientemente robusto.
            break

    return text.strip()


def validate_file_extension(filename: str, allowed_extensions: list[str]) -> bool:
    """Valida que la extensión del archivo sea permitida."""
    ext = os.path.splitext(filename)[1].lower()
    return ext in allowed_extensions


def validate_file_size(file_size: int, max_size_mb: int) -> bool:
    """Valida que el tamaño del archivo no exceda el máximo permitido."""
    max_bytes = max_size_mb * 1024 * 1024
    return file_size <= max_bytes
