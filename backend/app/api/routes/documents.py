"""
Endpoints de gestión de documentos (solo administradores).
"""

import os
import uuid
import shutil
from datetime import datetime
from typing import List, Optional

from fastapi import APIRouter, Depends, File, HTTPException, Query, UploadFile, status, BackgroundTasks
from sqlalchemy import select, func
from sqlalchemy.ext.asyncio import AsyncSession
from loguru import logger

from app.core.database import get_db, Document
from app.core.security import (
    get_current_admin,
    validate_file_extension,
    validate_file_size,
)
from app.core.config import get_settings
from app.services.indexing_service import get_indexing_service

router = APIRouter()


# ─── Helper ──────────────────────────────────────────────────────────────────

def _safe_filename(original: str) -> str:
    """Genera un nombre de archivo seguro y único."""
    ext = os.path.splitext(original)[1].lower()
    safe_name = f"{uuid.uuid4().hex}{ext}"
    return safe_name


# ─── Endpoints ───────────────────────────────────────────────────────────────

@router.post("/upload", summary="Subir documento")
async def upload_document(
    background_tasks: BackgroundTasks,
    file: UploadFile = File(...),
    db: AsyncSession = Depends(get_db),
    _admin: dict = Depends(get_current_admin),
):
    """
    Sube un documento (PDF o DOCX), lo registra en la base de datos
    y lo indexa en background.
    """
    settings = get_settings()

    # Validar extensión
    if not validate_file_extension(file.filename, settings.upload.allowed_extensions):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Tipo de archivo no permitido. Permitidos: {settings.upload.allowed_extensions}",
        )

    # Leer contenido para validar tamaño
    content = await file.read()
    if not validate_file_size(len(content), settings.upload.max_file_size_mb):
        raise HTTPException(
            status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
            detail=f"Archivo demasiado grande. Máximo: {settings.upload.max_file_size_mb}MB",
        )

    # Guardar archivo en disco
    safe_name = _safe_filename(file.filename)
    file_path = os.path.join(settings.uploads_path, safe_name)

    try:
        os.makedirs(settings.uploads_path, exist_ok=True)
        with open(file_path, "wb") as f:
            f.write(content)
    except Exception as e:
        logger.error(f"Error guardando archivo {file.filename}: {e}")
        raise HTTPException(status_code=500, detail="Error guardando el archivo.")

    # Registrar en base de datos
    ext = os.path.splitext(file.filename)[1].lower().lstrip(".")
    document_id = str(uuid.uuid4())
    document = Document(
        id=document_id,
        filename=safe_name,
        original_filename=file.filename,
        file_path=file_path,
        file_type=ext,
        file_size=len(content),
        status="pending",
    )
    db.add(document)
    await db.commit()

    logger.info(f"Documento registrado: {file.filename} → ID: {document_id}")

    # Indexar en background (no bloquea la respuesta al usuario)
    indexing_service = get_indexing_service()
    background_tasks.add_task(_index_document_task, document_id)

    return {
        "message": "Documento subido correctamente. Indexación en progreso.",
        "document": document.to_dict(),
    }


async def _index_document_task(document_id: str):
    """Tarea background para indexar el documento."""
    from app.core.database import get_session_factory
    session_factory = get_session_factory()
    async with session_factory() as db:
        indexing_service = get_indexing_service()
        await indexing_service.index_document(db, document_id)


@router.get("", summary="Listar documentos")
async def list_documents(
    search: Optional[str] = Query(None, description="Buscar por nombre"),
    status_filter: Optional[str] = Query(None, alias="status", description="Filtrar por estado"),
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
    db: AsyncSession = Depends(get_db),
    _admin: dict = Depends(get_current_admin),
):
    """Lista todos los documentos con paginación y filtros opcionales."""
    query = select(Document).order_by(Document.uploaded_at.desc())

    if search:
        query = query.where(
            Document.original_filename.ilike(f"%{search}%")
        )

    if status_filter:
        query = query.where(Document.status == status_filter)

    # Contar total
    count_query = select(func.count()).select_from(query.subquery())
    total_result = await db.execute(count_query)
    total = total_result.scalar()

    # Paginar
    query = query.offset((page - 1) * page_size).limit(page_size)
    result = await db.execute(query)
    documents = result.scalars().all()

    return {
        "total": total,
        "page": page,
        "page_size": page_size,
        "pages": (total + page_size - 1) // page_size,
        "documents": [doc.to_dict() for doc in documents],
    }


@router.get("/{document_id}", summary="Obtener documento")
async def get_document(
    document_id: str,
    db: AsyncSession = Depends(get_db),
    _admin: dict = Depends(get_current_admin),
):
    """Obtiene detalles de un documento específico."""
    result = await db.execute(
        select(Document).where(Document.id == document_id)
    )
    document = result.scalar_one_or_none()

    if not document:
        raise HTTPException(status_code=404, detail="Documento no encontrado")

    return document.to_dict()


@router.delete("/{document_id}", summary="Eliminar documento")
async def delete_document(
    document_id: str,
    db: AsyncSession = Depends(get_db),
    _admin: dict = Depends(get_current_admin),
):
    """Elimina un documento del sistema (archivo, ChromaDB y SQLite)."""
    settings = get_settings()
    indexing_service = get_indexing_service()

    success = await indexing_service.delete_document(
        db=db,
        document_id=document_id,
        uploads_path=settings.uploads_path,
    )

    if not success:
        raise HTTPException(status_code=404, detail="Documento no encontrado")

    return {"message": "Documento eliminado correctamente", "document_id": document_id}


@router.post("/{document_id}/reindex", summary="Reindexar documento")
async def reindex_document(
    document_id: str,
    background_tasks: BackgroundTasks,
    db: AsyncSession = Depends(get_db),
    _admin: dict = Depends(get_current_admin),
):
    """Reindexar un documento específico (regenera embeddings)."""
    result = await db.execute(
        select(Document).where(Document.id == document_id)
    )
    document = result.scalar_one_or_none()

    if not document:
        raise HTTPException(status_code=404, detail="Documento no encontrado")

    if not os.path.exists(document.file_path):
        raise HTTPException(status_code=400, detail="Archivo físico no encontrado")

    # Eliminar chunks previos de ChromaDB
    from app.services.vector_store import get_vector_store
    from app.core.database import DocumentChunk
    vector_store = get_vector_store()
    await vector_store.delete_document_chunks(document_id)

    # Eliminar chunks de SQLite
    from sqlalchemy import delete
    await db.execute(delete(DocumentChunk).where(DocumentChunk.document_id == document_id))

    document.status = "pending"
    document.chunk_count = 0
    document.indexed_at = None
    await db.commit()

    # Reindexar en background
    background_tasks.add_task(_index_document_task, document_id)

    return {"message": "Reindexación iniciada", "document_id": document_id}


@router.post("/reindex-all", summary="Reindexar todos los documentos")
async def reindex_all(
    db: AsyncSession = Depends(get_db),
    _admin: dict = Depends(get_current_admin),
):
    """Reindexar TODOS los documentos desde cero (operación pesada)."""
    indexing_service = get_indexing_service()
    result = await indexing_service.reindex_all_documents(db)
    return result


@router.get("/stats/summary", summary="Estadísticas de documentos")
async def documents_stats(
    db: AsyncSession = Depends(get_db),
    _admin: dict = Depends(get_current_admin),
):
    """Retorna estadísticas generales de los documentos indexados."""
    from app.services.vector_store import get_vector_store
    from sqlalchemy import func

    # Conteo por estado
    result = await db.execute(
        select(Document.status, func.count(Document.id))
        .group_by(Document.status)
    )
    status_counts = {row[0]: row[1] for row in result.all()}

    # Total de chunks
    vector_store = get_vector_store()
    vector_stats = await vector_store.get_collection_stats()

    # Tamaño total
    size_result = await db.execute(select(func.sum(Document.file_size)))
    total_size = size_result.scalar() or 0

    return {
        "by_status": status_counts,
        "total_documents": sum(status_counts.values()),
        "indexed_documents": status_counts.get("indexed", 0),
        "total_chunks": vector_stats.get("total_chunks", 0),
        "total_size_bytes": total_size,
        "total_size_mb": round(total_size / (1024 * 1024), 2),
        "vector_store_status": vector_stats.get("status"),
    }
