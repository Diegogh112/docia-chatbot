"""
Servicio de proveedor de IA.
Soporta Ollama (local) y Groq (API gratuita externa) de forma intercambiable.
"""

import asyncio
import json
from typing import AsyncGenerator, Optional
from abc import ABC, abstractmethod

import httpx
from loguru import logger

from app.core.config import get_settings


# =============================================================================
# PROMPT DEL SISTEMA - RESTRICCIÓN OBLIGATORIA
# =============================================================================
SYSTEM_PROMPT = """Eres un asistente especializado en consultar documentación interna organizacional.

Responde EXCLUSIVAMENTE utilizando la información disponible en el contexto recuperado.
No inventes información. No uses conocimiento externo.
Si el contexto no contiene la respuesta, responde exactamente:
"No tengo información registrada para responder esa consulta"

Cuando respondas:
- Sé preciso y conciso
- Cita la información relevante del contexto
- Si hay múltiples fuentes, integra la información coherentemente
- Responde en el mismo idioma en que se hace la pregunta"""


def build_rag_prompt(context_chunks: list, question: str) -> str:
    """
    Construye el prompt RAG con el contexto recuperado y la pregunta del usuario.
    
    Args:
        context_chunks: Lista de fragmentos de texto recuperados.
        question: Pregunta del usuario.
        
    Returns:
        Prompt formateado para el LLM.
    """
    if not context_chunks:
        context_text = "No se encontró información relevante en los documentos."
    else:
        context_parts = []
        for i, chunk in enumerate(context_chunks, 1):
            source = chunk.get("filename", "Documento desconocido")
            content = chunk.get("content", "")
            context_parts.append(f"[Fragmento {i} - Fuente: {source}]\n{content}")
        context_text = "\n\n---\n\n".join(context_parts)

    return f"""CONTEXTO RECUPERADO DE DOCUMENTOS:
{context_text}

---

PREGUNTA DEL USUARIO:
{question}

INSTRUCCIÓN: Responde la pregunta usando ÚNICAMENTE la información del contexto anterior."""


# =============================================================================
# INTERFACE BASE
# =============================================================================
class AIProvider(ABC):
    """Interfaz base para proveedores de IA."""

    @abstractmethod
    async def generate(self, system_prompt: str, user_prompt: str) -> str:
        """Genera una respuesta completa."""
        pass

    @abstractmethod
    async def health_check(self) -> dict:
        """Verifica el estado del proveedor."""
        pass

    @abstractmethod
    def get_provider_name(self) -> str:
        pass


# =============================================================================
# PROVEEDOR OLLAMA
# =============================================================================
class OllamaProvider(AIProvider):
    """
    Proveedor de IA local usando Ollama.
    Permite ejecutar la aplicación completamente offline.
    """

    def __init__(self):
        settings = get_settings()
        self.base_url = settings.ollama.base_url
        self.model = settings.ollama.model
        self.temperature = settings.rag.temperature
        self.max_tokens = settings.rag.max_tokens

    def get_provider_name(self) -> str:
        return f"Ollama ({self.model})"

    async def generate(self, system_prompt: str, user_prompt: str) -> str:
        """
        Genera respuesta usando la API de Ollama.
        Usa el endpoint /api/chat para soporte de mensajes estructurados.
        """
        payload = {
            "model": self.model,
            "messages": [
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_prompt},
            ],
            "stream": False,
            "options": {
                "temperature": self.temperature,
                "num_predict": self.max_tokens,
            },
        }

        try:
            async with httpx.AsyncClient(timeout=120.0) as client:
                response = await client.post(
                    f"{self.base_url}/api/chat",
                    json=payload,
                )
                response.raise_for_status()
                data = response.json()
                content = data.get("message", {}).get("content", "")

                if not content:
                    raise ValueError("Ollama retornó respuesta vacía.")

                return content.strip()

        except httpx.ConnectError:
            raise ConnectionError(
                f"No se puede conectar a Ollama en {self.base_url}. "
                "Verifique que el servicio esté activo."
            )
        except httpx.HTTPStatusError as e:
            raise RuntimeError(f"Error HTTP de Ollama: {e.response.status_code} - {e.response.text}")
        except Exception as e:
            logger.error(f"Error en OllamaProvider.generate: {e}")
            raise

    async def health_check(self) -> dict:
        """Verifica disponibilidad de Ollama y el modelo configurado."""
        try:
            async with httpx.AsyncClient(timeout=10.0) as client:
                # Verificar que el servicio responde
                resp = await client.get(f"{self.base_url}/api/tags")
                resp.raise_for_status()
                data = resp.json()

                models = [m.get("name", "") for m in data.get("models", [])]
                model_available = any(self.model in m for m in models)

                return {
                    "status": "ok",
                    "provider": "ollama",
                    "model": self.model,
                    "model_available": model_available,
                    "available_models": models,
                    "url": self.base_url,
                }
        except Exception as e:
            return {
                "status": "error",
                "provider": "ollama",
                "model": self.model,
                "error": str(e),
                "url": self.base_url,
            }

    async def list_models(self) -> list:
        """Lista los modelos disponibles en Ollama."""
        try:
            async with httpx.AsyncClient(timeout=10.0) as client:
                resp = await client.get(f"{self.base_url}/api/tags")
                resp.raise_for_status()
                data = resp.json()
                return [m.get("name", "") for m in data.get("models", [])]
        except Exception:
            return []


# =============================================================================
# PROVEEDOR GROQ
# =============================================================================
class GroqProvider(AIProvider):
    """
    Proveedor de IA usando Groq API (gratuita con límites).
    Usado como alternativa cuando Ollama no está disponible.
    """

    def __init__(self):
        settings = get_settings()
        self.api_key = settings.groq.api_key
        self.model = settings.groq.model
        self.base_url = settings.groq.base_url
        self.temperature = settings.rag.temperature
        self.max_tokens = settings.rag.max_tokens

    def get_provider_name(self) -> str:
        return f"Groq ({self.model})"

    async def generate(self, system_prompt: str, user_prompt: str) -> str:
        """Genera respuesta usando la API compatible con OpenAI de Groq."""
        if not self.api_key:
            raise ValueError(
                "API Key de Groq no configurada. "
                "Configure groq.api_key en config.json o variable de entorno GROQ_API_KEY."
            )

        payload = {
            "model": self.model,
            "messages": [
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_prompt},
            ],
            "temperature": self.temperature,
            "max_tokens": self.max_tokens,
        }

        headers = {
            "Authorization": f"Bearer {self.api_key}",
            "Content-Type": "application/json",
        }

        try:
            async with httpx.AsyncClient(timeout=60.0) as client:
                response = await client.post(
                    f"{self.base_url}/chat/completions",
                    json=payload,
                    headers=headers,
                )
                response.raise_for_status()
                data = response.json()
                content = data["choices"][0]["message"]["content"]

                if not content:
                    raise ValueError("Groq retornó respuesta vacía.")

                return content.strip()

        except httpx.HTTPStatusError as e:
            error_detail = ""
            try:
                error_detail = e.response.json().get("error", {}).get("message", "")
            except Exception:
                pass
            raise RuntimeError(f"Error Groq API ({e.response.status_code}): {error_detail}")
        except Exception as e:
            logger.error(f"Error en GroqProvider.generate: {e}")
            raise

    async def health_check(self) -> dict:
        """Verifica disponibilidad de la API de Groq."""
        if not self.api_key:
            return {
                "status": "not_configured",
                "provider": "groq",
                "model": self.model,
                "error": "API Key no configurada",
            }

        try:
            headers = {"Authorization": f"Bearer {self.api_key}"}
            async with httpx.AsyncClient(timeout=10.0) as client:
                resp = await client.get(f"{self.base_url}/models", headers=headers)
                resp.raise_for_status()
                return {
                    "status": "ok",
                    "provider": "groq",
                    "model": self.model,
                }
        except Exception as e:
            return {
                "status": "error",
                "provider": "groq",
                "model": self.model,
                "error": str(e),
            }


# =============================================================================
# FACTORY Y SERVICIO PRINCIPAL
# =============================================================================
class AIService:
    """
    Servicio principal de IA. Selecciona el proveedor según la configuración
    y expone métodos de alto nivel para el pipeline RAG.
    """

    def get_provider(self) -> AIProvider:
        """Retorna el proveedor de IA configurado actualmente."""
        settings = get_settings()
        provider = settings.ai_provider.lower()

        if provider == "groq":
            return GroqProvider()
        else:
            return OllamaProvider()  # Ollama por defecto

    async def answer_question(
        self, question: str, context_chunks: list
    ) -> str:
        """
        Genera una respuesta a la pregunta usando el contexto RAG.
        
        Args:
            question: Pregunta sanitizada del usuario.
            context_chunks: Lista de dicts con 'content', 'filename', etc.
            
        Returns:
            Respuesta generada por el LLM.
        """
        provider = self.get_provider()
        user_prompt = build_rag_prompt(context_chunks, question)

        logger.info(
            f"Generando respuesta con {provider.get_provider_name()}. "
            f"Contexto: {len(context_chunks)} chunks."
        )

        try:
            response = await provider.generate(SYSTEM_PROMPT, user_prompt)
            return response
        except Exception as e:
            logger.error(f"Error generando respuesta: {e}")
            raise

    async def health_check(self) -> dict:
        """Verifica el estado del proveedor de IA activo."""
        provider = self.get_provider()
        return await provider.health_check()


# Singleton del servicio
_ai_service: Optional[AIService] = None


def get_ai_service() -> AIService:
    global _ai_service
    if _ai_service is None:
        _ai_service = AIService()
    return _ai_service
