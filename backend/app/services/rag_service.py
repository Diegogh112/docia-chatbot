"""
Servicio RAG principal.
Orquesta el pipeline completo: pregunta → búsqueda semántica → generación → respuesta con fuentes.
"""

import time
from typing import List, Optional

from loguru import logger

from app.core.config import get_settings
from app.core.security import sanitize_input
from app.services.vector_store import get_vector_store, SearchResult
from app.services.ai_provider import get_ai_service


class RAGResponse:
    """Respuesta completa del pipeline RAG."""

    def __init__(
        self,
        answer: str,
        sources: List[dict],
        processing_time: float,
        chunks_retrieved: int,
        query: str,
    ):
        self.answer = answer
        self.sources = sources          # Lista de fuentes únicas utilizadas
        self.processing_time = processing_time
        self.chunks_retrieved = chunks_retrieved
        self.query = query

    def to_dict(self) -> dict:
        return {
            "answer": self.answer,
            "sources": self.sources,
            "processing_time": round(self.processing_time, 2),
            "chunks_retrieved": self.chunks_retrieved,
            "query": self.query,
        }


class RAGService:
    """
    Servicio de Retrieval Augmented Generation.
    
    Pipeline:
    1. Sanitizar pregunta
    2. Generar embedding de la pregunta
    3. Buscar chunks más relevantes en ChromaDB
    4. Construir contexto
    5. Enviar contexto + pregunta al LLM
    6. Retornar respuesta con fuentes
    """

    def __init__(self):
        self.vector_store = get_vector_store()
        self.ai_service = get_ai_service()

    async def query(self, question: str) -> RAGResponse:
        """
        Procesa una consulta del usuario a través del pipeline RAG completo.
        
        Args:
            question: Pregunta del usuario en lenguaje natural.
            
        Returns:
            RAGResponse con respuesta, fuentes y metadatos.
        """
        start_time = time.time()
        settings = get_settings()

        # 1. Sanitizar entrada
        clean_question = sanitize_input(question)
        if not clean_question:
            return RAGResponse(
                answer="Por favor, ingrese una pregunta válida.",
                sources=[],
                processing_time=0.0,
                chunks_retrieved=0,
                query=question,
            )

        logger.info(f"RAG Query: '{clean_question[:80]}...'")

        # 2-3. Búsqueda semántica en ChromaDB
        top_k = settings.rag.top_k
        search_results: List[SearchResult] = await self.vector_store.search(
            query=clean_question,
            top_k=top_k,
        )

        # 4. Construir contexto para el LLM
        context_chunks = []
        for result in search_results:
            context_chunks.append({
                "content": result.content,
                "filename": result.filename,
                "document_id": result.document_id,
                "chunk_index": result.chunk_index,
                "score": result.score,
            })

        # 5. Generar respuesta con el LLM
        try:
            answer = await self.ai_service.answer_question(
                question=clean_question,
                context_chunks=context_chunks,
            )
        except ConnectionError as e:
            logger.error(f"Error de conexión con IA: {e}")
            answer = (
                "Error de conexión con el servicio de IA. "
                "Verifique que Ollama esté activo o configure Groq como alternativa."
            )
        except Exception as e:
            logger.error(f"Error generando respuesta: {e}")
            answer = "Ocurrió un error al procesar su consulta. Por favor, intente nuevamente."

        # 6. Construir lista de fuentes únicas
        sources = self._build_sources(search_results)

        processing_time = time.time() - start_time
        logger.info(
            f"RAG completado en {processing_time:.2f}s. "
            f"Chunks: {len(search_results)}. Fuentes: {len(sources)}."
        )

        return RAGResponse(
            answer=answer,
            sources=sources,
            processing_time=processing_time,
            chunks_retrieved=len(search_results),
            query=clean_question,
        )

    def _build_sources(self, search_results: List[SearchResult]) -> List[dict]:
        """
        Construye lista de fuentes únicas a partir de los resultados de búsqueda.
        Deduplicar por documento y ordenar por relevancia.
        """
        seen_documents = {}

        for result in search_results:
            doc_id = result.document_id
            if doc_id not in seen_documents:
                seen_documents[doc_id] = {
                    "filename": result.filename,
                    "document_id": doc_id,
                    "relevance_score": result.score,
                    "chunks_used": 1,
                    "chunk_indexes": [result.chunk_index],
                }
            else:
                seen_documents[doc_id]["chunks_used"] += 1
                seen_documents[doc_id]["chunk_indexes"].append(result.chunk_index)
                # Mantener el score más alto
                if result.score > seen_documents[doc_id]["relevance_score"]:
                    seen_documents[doc_id]["relevance_score"] = result.score

        # Ordenar por relevancia
        sources = sorted(
            seen_documents.values(),
            key=lambda x: x["relevance_score"],
            reverse=True,
        )

        # Formatear scores como porcentaje
        for source in sources:
            source["relevance_score"] = round(source["relevance_score"] * 100, 1)

        return sources


# Singleton
_rag_service: Optional[RAGService] = None


def get_rag_service() -> RAGService:
    global _rag_service
    if _rag_service is None:
        _rag_service = RAGService()
    return _rag_service
