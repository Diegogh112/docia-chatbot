"""
Servicio de base de datos vectorial con ChromaDB.
Gestiona embeddings y búsqueda semántica.
"""

import asyncio
import os
from typing import List, Optional
from functools import lru_cache

import chromadb
from chromadb.config import Settings as ChromaSettings
from loguru import logger

from app.core.config import get_settings
from app.services.document_processor import DocumentChunkData


class SearchResult:
    """Resultado de una búsqueda semántica."""

    def __init__(
        self,
        content: str,
        document_id: str,
        filename: str,
        chunk_index: int,
        score: float,
        metadata: dict = None,
    ):
        self.content = content
        self.document_id = document_id
        self.filename = filename
        self.chunk_index = chunk_index
        self.score = score  # Similaridad (0-1, mayor = más relevante)
        self.metadata = metadata or {}

    def to_dict(self) -> dict:
        return {
            "content": self.content,
            "document_id": self.document_id,
            "filename": self.filename,
            "chunk_index": self.chunk_index,
            "score": round(self.score, 4),
            "metadata": self.metadata,
        }


class VectorStoreService:
    """
    Servicio de almacenamiento y búsqueda vectorial usando ChromaDB.
    
    Soporta dos modos según la configuración:
    - Embebido (por defecto): ChromaDB corre en proceso, persiste en disco local.
      Funciona en Windows local y en Railway/Render sin servicios adicionales.
    - HTTP: ChromaDB corre como servidor separado (solo si chromadb.mode = "http").
    
    Los embeddings son generados por el modelo configurado (Ollama o sentence-transformers).
    """

    def __init__(self):
        self._client = None
        self._collection = None
        self._embedding_function = None

    def _get_embedding_function(self):
        """
        Obtiene la función de embedding según el proveedor configurado.
        - Si AI provider es ollama: usa OllamaEmbeddingFunction
        - Si AI provider es groq (o Ollama no disponible): usa SentenceTransformerEmbeddingFunction
          con el modelo 'all-MiniLM-L6-v2' (se descarga automáticamente, ~90MB, gratis)
        """
        if self._embedding_function is not None:
            return self._embedding_function

        settings = get_settings()

        if settings.ai_provider == "ollama":
            try:
                from chromadb.utils.embedding_functions import OllamaEmbeddingFunction
                self._embedding_function = OllamaEmbeddingFunction(
                    url=f"{settings.ollama.base_url}/api/embeddings",
                    model_name=settings.ollama.embedding_model,
                )
                logger.info(f"Embeddings: Ollama ({settings.ollama.embedding_model})")
            except Exception as e:
                logger.warning(f"Ollama embeddings no disponible: {e}. Usando sentence-transformers.")
                self._embedding_function = self._get_sentence_transformer_ef()
        else:
            # Groq no genera embeddings, usar sentence-transformers local
            self._embedding_function = self._get_sentence_transformer_ef()

        return self._embedding_function

    def _get_sentence_transformer_ef(self):
        """Embedding local con sentence-transformers (sin Ollama, sin costo)."""
        from chromadb.utils.embedding_functions import SentenceTransformerEmbeddingFunction
        ef = SentenceTransformerEmbeddingFunction(
            model_name="all-MiniLM-L6-v2",
            device="cpu",
        )
        logger.info("Embeddings: sentence-transformers/all-MiniLM-L6-v2 (local)")
        return ef

    def _get_client(self):
        """
        Obtiene cliente ChromaDB según el modo configurado.
        Por defecto usa modo embebido (persist_directory en disco).
        """
        if self._client is not None:
            return self._client

        settings = get_settings()
        mode = settings.chromadb.mode  # "embedded" o "http"

        if mode == "http":
            # Modo servidor HTTP (para Docker o ChromaDB remoto)
            self._client = chromadb.HttpClient(
                host=settings.chromadb.host,
                port=settings.chromadb.port,
                settings=ChromaSettings(anonymized_telemetry=False),
            )
            self._client.heartbeat()
            logger.info(f"ChromaDB HTTP: {settings.chromadb.host}:{settings.chromadb.port}")
        else:
            # Modo embebido: persiste en disco, sin servidor separado
            persist_path = settings.vector_db_path
            os.makedirs(persist_path, exist_ok=True)
            self._client = chromadb.PersistentClient(
                path=persist_path,
                settings=ChromaSettings(anonymized_telemetry=False),
            )
            logger.info(f"ChromaDB embebido en: {persist_path}")

        return self._client

    def _get_collection(self):
        """Obtiene o crea la colección de documentos."""
        if self._collection is not None:
            return self._collection

        settings = get_settings()
        client = self._get_client()

        self._collection = client.get_or_create_collection(
            name=settings.chromadb.collection_name,
            embedding_function=self._get_embedding_function(),
            metadata={"hnsw:space": "cosine"},  # Usar similitud coseno
        )
        logger.info(f"Colección '{settings.chromadb.collection_name}' lista. Items: {self._collection.count()}")
        return self._collection

    def reset_client(self):
        """Resetea el cliente (útil si ChromaDB se reinicia)."""
        self._client = None
        self._collection = None
        self._embedding_function = None

    async def index_chunks(self, chunks: List[DocumentChunkData]) -> List[str]:
        """
        Indexa una lista de chunks en ChromaDB.
        
        Args:
            chunks: Lista de DocumentChunkData a indexar.
            
        Returns:
            Lista de IDs de ChromaDB asignados.
        """
        if not chunks:
            return []

        collection = await asyncio.to_thread(self._get_collection)

        ids = [chunk.id for chunk in chunks]
        documents = [chunk.content for chunk in chunks]
        metadatas = [
            {
                "document_id": chunk.document_id,
                "filename": chunk.filename,
                "chunk_index": chunk.chunk_index,
                **{k: str(v) for k, v in chunk.metadata.items()},
            }
            for chunk in chunks
        ]

        # ChromaDB procesa en lotes para mejor rendimiento
        batch_size = 50
        chroma_ids = []

        for i in range(0, len(chunks), batch_size):
            batch_ids = ids[i : i + batch_size]
            batch_docs = documents[i : i + batch_size]
            batch_metas = metadatas[i : i + batch_size]

            await asyncio.to_thread(
                collection.add,
                ids=batch_ids,
                documents=batch_docs,
                metadatas=batch_metas,
            )
            chroma_ids.extend(batch_ids)
            logger.debug(f"Indexados chunks {i} a {i + len(batch_ids)}")

        logger.info(f"Total indexado: {len(chroma_ids)} chunks en ChromaDB.")
        return chroma_ids

    async def search(self, query: str, top_k: int = 5) -> List[SearchResult]:
        """
        Realiza búsqueda semántica por similaridad coseno.
        
        Args:
            query: Pregunta del usuario en lenguaje natural.
            top_k: Número máximo de resultados a retornar.
            
        Returns:
            Lista de SearchResult ordenados por relevancia.
        """
        collection = await asyncio.to_thread(self._get_collection)
        total_items = await asyncio.to_thread(lambda: collection.count())

        if total_items == 0:
            logger.warning("No hay documentos indexados en ChromaDB.")
            return []

        # Limitar top_k a los items disponibles
        effective_top_k = min(top_k, total_items)

        results = await asyncio.to_thread(
            collection.query,
            query_texts=[query],
            n_results=effective_top_k,
            include=["documents", "metadatas", "distances"],
        )

        search_results = []
        if not results or not results.get("ids") or not results["ids"][0]:
            return []

        for idx, (doc_id, document, metadata, distance) in enumerate(
            zip(
                results["ids"][0],
                results["documents"][0],
                results["metadatas"][0],
                results["distances"][0],
            )
        ):
            # ChromaDB retorna distancia coseno (0=idéntico, 2=opuesto)
            # Convertir a score de similaridad (0-1)
            similarity = max(0.0, 1.0 - distance / 2.0)

            result = SearchResult(
                content=document,
                document_id=metadata.get("document_id", ""),
                filename=metadata.get("filename", ""),
                chunk_index=int(metadata.get("chunk_index", 0)),
                score=similarity,
                metadata=metadata,
            )
            search_results.append(result)

        # Ordenar por score descendente
        search_results.sort(key=lambda x: x.score, reverse=True)

        logger.debug(
            f"Búsqueda semántica: '{query[:50]}...' → {len(search_results)} resultados. "
            f"Mejor score: {search_results[0].score:.4f}" if search_results else "Sin resultados"
        )
        return search_results

    async def delete_document_chunks(self, document_id: str) -> int:
        """
        Elimina todos los chunks de un documento de ChromaDB.
        
        Args:
            document_id: ID del documento a eliminar.
            
        Returns:
            Número de chunks eliminados.
        """
        collection = await asyncio.to_thread(self._get_collection)

        # Buscar todos los chunks del documento
        results = await asyncio.to_thread(
            collection.get,
            where={"document_id": document_id},
            include=["metadatas"],
        )

        if not results or not results.get("ids"):
            return 0

        chunk_ids = results["ids"]
        await asyncio.to_thread(collection.delete, ids=chunk_ids)

        logger.info(f"Eliminados {len(chunk_ids)} chunks del documento {document_id} de ChromaDB.")
        return len(chunk_ids)

    async def get_collection_stats(self) -> dict:
        """Retorna estadísticas de la colección."""
        try:
            collection = await asyncio.to_thread(self._get_collection)
            count = await asyncio.to_thread(lambda: collection.count())
            return {"total_chunks": count, "status": "connected"}
        except Exception as e:
            return {"total_chunks": 0, "status": "error", "error": str(e)}

    async def reindex_all(self, all_chunks: List[DocumentChunkData]) -> None:
        """
        Reindexar toda la base documental desde cero.
        Elimina la colección existente y crea una nueva.
        """
        settings = get_settings()
        client = await asyncio.to_thread(self._get_client)

        # Eliminar colección existente
        try:
            await asyncio.to_thread(client.delete_collection, settings.chromadb.collection_name)
            logger.info(f"Colección '{settings.chromadb.collection_name}' eliminada para reindexación.")
        except Exception:
            pass

        # Resetear referencia local
        self._collection = None

        # Reindexar
        if all_chunks:
            await self.index_chunks(all_chunks)
            logger.info(f"Reindexación completa: {len(all_chunks)} chunks.")


# Instancia singleton del servicio
_vector_store: Optional[VectorStoreService] = None


def get_vector_store() -> VectorStoreService:
    """Retorna la instancia singleton del vector store."""
    global _vector_store
    if _vector_store is None:
        _vector_store = VectorStoreService()
    return _vector_store
