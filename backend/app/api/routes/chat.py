"""
Endpoints de chat - interfaz principal para usuarios.
"""

import uuid
from datetime import datetime
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, Field
from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession
from loguru import logger

from app.core.database import get_db, ChatSession, ChatMessage
from app.services.rag_service import get_rag_service
import json

router = APIRouter()


# ─── Schemas ─────────────────────────────────────────────────────────────────

class ChatRequest(BaseModel):
    question: str = Field(..., min_length=1, max_length=2000, description="Pregunta del usuario")
    session_id: Optional[str] = Field(None, description="ID de sesión existente (opcional)")


class ChatResponse(BaseModel):
    answer: str
    sources: list
    session_id: str
    message_id: str
    processing_time: float
    chunks_retrieved: int


# ─── Endpoints ───────────────────────────────────────────────────────────────

@router.post("", response_model=ChatResponse, summary="Realizar consulta")
async def chat(
    request: ChatRequest,
    db: AsyncSession = Depends(get_db),
):
    """
    Endpoint principal de consulta. El usuario envía una pregunta y recibe
    una respuesta generada exclusivamente desde los documentos indexados.
    """
    # Gestionar sesión de chat
    session_id = request.session_id
    if session_id:
        # Verificar que la sesión existe
        result = await db.execute(
            select(ChatSession).where(ChatSession.id == session_id)
        )
        session = result.scalar_one_or_none()
        if not session:
            session_id = None  # Crear nueva sesión si no existe

    if not session_id:
        session_id = str(uuid.uuid4())
        session = ChatSession(id=session_id)
        db.add(session)
        await db.flush()

    # Procesar con pipeline RAG
    rag_service = get_rag_service()
    try:
        rag_response = await rag_service.query(request.question)
    except Exception as e:
        logger.error(f"Error en pipeline RAG: {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Error procesando consulta: {str(e)}",
        )

    # Guardar mensaje del usuario en historial
    user_message = ChatMessage(
        id=str(uuid.uuid4()),
        session_id=session_id,
        role="user",
        content=request.question,
    )
    db.add(user_message)

    # Guardar respuesta del asistente
    assistant_message_id = str(uuid.uuid4())
    assistant_message = ChatMessage(
        id=assistant_message_id,
        session_id=session_id,
        role="assistant",
        content=rag_response.answer,
        sources=json.dumps(rag_response.sources, ensure_ascii=False),
        processing_time=rag_response.processing_time,
    )
    db.add(assistant_message)

    # Actualizar contador de mensajes de la sesión
    await db.execute(
        update(ChatSession)
        .where(ChatSession.id == session_id)
        .values(
            message_count=ChatSession.message_count + 2,
            last_activity=datetime.utcnow(),
        )
    )

    await db.commit()

    return ChatResponse(
        answer=rag_response.answer,
        sources=rag_response.sources,
        session_id=session_id,
        message_id=assistant_message_id,
        processing_time=rag_response.processing_time,
        chunks_retrieved=rag_response.chunks_retrieved,
    )


@router.get("/session/{session_id}/history", summary="Historial de sesión")
async def get_session_history(
    session_id: str,
    db: AsyncSession = Depends(get_db),
):
    """Retorna el historial completo de mensajes de una sesión."""
    result = await db.execute(
        select(ChatSession).where(ChatSession.id == session_id)
    )
    session = result.scalar_one_or_none()

    if not session:
        raise HTTPException(status_code=404, detail="Sesión no encontrada")

    msg_result = await db.execute(
        select(ChatMessage)
        .where(ChatMessage.session_id == session_id)
        .order_by(ChatMessage.created_at.asc())
    )
    messages = msg_result.scalars().all()

    return {
        "session_id": session_id,
        "message_count": session.message_count,
        "created_at": session.created_at.isoformat(),
        "last_activity": session.last_activity.isoformat(),
        "messages": [
            {
                "id": msg.id,
                "role": msg.role,
                "content": msg.content,
                "sources": json.loads(msg.sources) if msg.sources else [],
                "processing_time": msg.processing_time,
                "created_at": msg.created_at.isoformat(),
            }
            for msg in messages
        ],
    }
