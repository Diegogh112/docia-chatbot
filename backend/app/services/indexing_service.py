"""
Servicio de indexación de documentos.
Orquesta el flujo: archivo → texto → chunks → embeddings → ChromaDB → SQLite.
"""

import os
import uuid
from datetime import datetime
from typing import Optional

from loguru import logger
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import Document, DocumentChunk
from app.services.document_processor import DocumentProcessor
from app.services.vector_store import get_vector_store


class IndexingService:
    """
    Orquestador del pipeline de indexación de documentos.
    Garantiza consistencia entre SQLite (metadata) y ChromaDB (vectores).
    """

    def __init__(self):
        self.processor = DocumentProcessor()
        self.vector_store = get_vector_store()

    async def index_document(
        self,
        db: AsyncSession,
        document_id: str,
    ) -> bool:
        """
        Indexa un documento que ya está registrado en la base de datos.
        
        Pipeline:
        1. Obtener documento de SQLite
        2. Extraer texto del archivo
        3. Dividir en chunks
        4. Generar embeddings y guardar en ChromaDB
        5. Guardar chunks en SQLite
        6. Actualizar estado del documento
        
        Returns:
            True si la indexación fue exitosa.
        """
        # 1. Obtener documento
        result = await db.execute(
            select(Document).where(Document.id == document_id)
        )
        document = result.scalar_one_or_none()

        if not document:
            logger.error(f"Documento no encontrado: {document_id}")
            return False

        logger.info(f"Iniciando indexación: {document.original_filename}")

        # Marcar como en proceso
        document.status = "processing"
        await db.commit()

        try:
            # 2-3. Extraer texto y dividir en chunks
            chunk_data_list = self.processor.process_document(
                file_path=document.file_path,
                document_id=document_id,
                filename=document.original_filename,
            )

            if not chunk_data_list:
                raise ValueError("El procesamiento no generó chunks.")

            # 4. Indexar en ChromaDB (genera embeddings automáticamente)
            chroma_ids = await self.vector_store.index_chunks(chunk_data_list)

            # 5. Guardar chunks en SQLite (para referencia y eliminación)
            for chunk_data, chroma_id in zip(chunk_data_list, chroma_ids):
                db_chunk = DocumentChunk(
                    id=chunk_data.id,
                    document_id=document_id,
                    chunk_index=chunk_data.chunk_index,
                    content=chunk_data.content,
                    chroma_id=chroma_id,
                )
                db.add(db_chunk)

            # 6. Actualizar estado
            document.status = "indexed"
            document.chunk_count = len(chunk_data_list)
            document.indexed_at = datetime.utcnow()
            document.error_message = None

            await db.commit()
            logger.info(
                f"Documento '{document.original_filename}' indexado exitosamente. "
                f"Chunks: {len(chunk_data_list)}"
            )
            return True

        except Exception as e:
            logger.error(f"Error indexando '{document.original_filename}': {e}")
            document.status = "error"
            document.error_message = str(e)[:500]
            await db.commit()
            return False

    async def delete_document(
        self,
        db: AsyncSession,
        document_id: str,
        uploads_path: str,
    ) -> bool:
        """
        Elimina un documento de todas las fuentes:
        - Archivo físico
        - ChromaDB (vectores)
        - SQLite (metadata y chunks)
        
        Returns:
            True si la eliminación fue exitosa.
        """
        result = await db.execute(
            select(Document).where(Document.id == document_id)
        )
        document = result.scalar_one_or_none()

        if not document:
            logger.warning(f"Intento de eliminar documento inexistente: {document_id}")
            return False

        logger.info(f"Eliminando documento: {document.original_filename}")

        try:
            # Eliminar vectores de ChromaDB
            if document.status == "indexed":
                deleted_chunks = await self.vector_store.delete_document_chunks(document_id)
                logger.debug(f"Eliminados {deleted_chunks} chunks de ChromaDB.")

            # Eliminar archivo físico
            file_path = document.file_path
            if os.path.exists(file_path):
                os.remove(file_path)
                logger.debug(f"Archivo eliminado: {file_path}")

            # Eliminar de SQLite (cascade elimina chunks también)
            await db.delete(document)
            await db.commit()

            logger.info(f"Documento '{document.original_filename}' eliminado completamente.")
            return True

        except Exception as e:
            logger.error(f"Error eliminando documento {document_id}: {e}")
            await db.rollback()
            return False

    async def reindex_all_documents(self, db: AsyncSession) -> dict:
        """
        Reindexar todos los documentos desde cero.
        Útil cuando se cambia el modelo de embeddings.
        
        Returns:
            Dict con resultados: total, exitosos, fallidos.
        """
        logger.info("Iniciando reindexación completa de todos los documentos.")

        # Obtener todos los documentos con archivo disponible
        result = await db.execute(
            select(Document).where(Document.status.in_(["indexed", "error", "processing"]))
        )
        documents = result.scalars().all()

        if not documents:
            return {"total": 0, "success": 0, "failed": 0, "message": "No hay documentos para reindexar."}

        # Limpiar ChromaDB completamente
        await self.vector_store.reindex_all([])
        logger.info("ChromaDB limpiada. Reindexando documentos...")

        # Eliminar chunks de SQLite
        for doc in documents:
            result_chunks = await db.execute(
                select(DocumentChunk).where(DocumentChunk.document_id == doc.id)
            )
            chunks = result_chunks.scalars().all()
            for chunk in chunks:
                await db.delete(chunk)
        await db.commit()

        # Reindexar cada documento
        success_count = 0
        failed_count = 0

        for document in documents:
            if not os.path.exists(document.file_path):
                logger.warning(f"Archivo no encontrado para reindexar: {document.file_path}")
                document.status = "error"
                document.error_message = "Archivo físico no encontrado"
                failed_count += 1
                continue

            document.status = "pending"
            await db.commit()

            ok = await self.index_document(db, document.id)
            if ok:
                success_count += 1
            else:
                failed_count += 1

        return {
            "total": len(documents),
            "success": success_count,
            "failed": failed_count,
            "message": f"Reindexación completa: {success_count}/{len(documents)} exitosos.",
        }


# Singleton
_indexing_service: Optional[IndexingService] = None


def get_indexing_service() -> IndexingService:
    global _indexing_service
    if _indexing_service is None:
        _indexing_service = IndexingService()
    return _indexing_service
