"""
Procesador de documentos: extrae texto, divide en chunks y gestiona metadatos.
Soporta PDF y DOCX. Arquitectura preparada para XLSX, PPTX, TXT.
"""

import os
import uuid
from datetime import datetime
from pathlib import Path
from typing import List, Tuple

from loguru import logger

# Procesadores por tipo de archivo
import pypdf
import docx as python_docx
from langchain.text_splitter import RecursiveCharacterTextSplitter

from app.core.config import get_settings


class DocumentChunkData:
    """Representa un fragmento de texto extraído de un documento."""

    def __init__(
        self,
        content: str,
        chunk_index: int,
        document_id: str,
        filename: str,
        metadata: dict = None,
    ):
        self.id = str(uuid.uuid4())
        self.content = content
        self.chunk_index = chunk_index
        self.document_id = document_id
        self.filename = filename
        self.metadata = metadata or {}


class DocumentProcessor:
    """
    Procesa documentos: extrae texto y los divide en chunks
    para su posterior indexación en ChromaDB.
    """

    def __init__(self):
        settings = get_settings()
        self.chunk_size = settings.rag.chunk_size
        self.chunk_overlap = settings.rag.chunk_overlap

        self.text_splitter = RecursiveCharacterTextSplitter(
            chunk_size=self.chunk_size,
            chunk_overlap=self.chunk_overlap,
            length_function=len,
            separators=["\n\n", "\n", ". ", "? ", "! ", " ", ""],
        )

    def process_document(
        self, file_path: str, document_id: str, filename: str
    ) -> List[DocumentChunkData]:
        """
        Procesa un documento completo: extrae texto y lo divide en chunks.
        
        Args:
            file_path: Ruta al archivo en disco.
            document_id: ID del documento en la base de datos.
            filename: Nombre original del archivo.
            
        Returns:
            Lista de DocumentChunkData listos para indexar.
        """
        ext = Path(file_path).suffix.lower()
        logger.info(f"Procesando documento: {filename} (tipo: {ext})")

        text, metadata = self._extract_text(file_path, ext, filename)

        if not text or not text.strip():
            raise ValueError(f"No se pudo extraer texto del documento: {filename}")

        # Dividir en chunks
        raw_chunks = self.text_splitter.split_text(text)
        logger.info(f"Documento '{filename}' dividido en {len(raw_chunks)} chunks.")

        chunks = []
        for idx, chunk_text in enumerate(raw_chunks):
            if not chunk_text.strip():
                continue
            chunk = DocumentChunkData(
                content=chunk_text.strip(),
                chunk_index=idx,
                document_id=document_id,
                filename=filename,
                metadata={**metadata, "chunk_index": idx, "total_chunks": len(raw_chunks)},
            )
            chunks.append(chunk)

        return chunks

    def _extract_text(
        self, file_path: str, ext: str, filename: str
    ) -> Tuple[str, dict]:
        """
        Extrae texto según el tipo de archivo.
        
        Returns:
            Tupla (texto_completo, metadatos).
        """
        if ext == ".pdf":
            return self._extract_pdf(file_path, filename)
        elif ext == ".docx":
            return self._extract_docx(file_path, filename)
        # Arquitectura preparada para extensiones futuras:
        # elif ext == ".txt":
        #     return self._extract_txt(file_path, filename)
        # elif ext == ".xlsx":
        #     return self._extract_xlsx(file_path, filename)
        # elif ext == ".pptx":
        #     return self._extract_pptx(file_path, filename)
        else:
            raise ValueError(f"Tipo de archivo no soportado: {ext}")

    def _extract_pdf(self, file_path: str, filename: str) -> Tuple[str, dict]:
        """Extrae texto de un PDF usando pypdf."""
        full_text = []
        metadata = {"file_type": "pdf", "filename": filename}

        try:
            reader = pypdf.PdfReader(file_path)
            metadata["page_count"] = len(reader.pages)

            # Extraer metadatos del PDF si están disponibles
            if reader.metadata:
                if reader.metadata.get("/Title"):
                    metadata["title"] = str(reader.metadata.get("/Title"))
                if reader.metadata.get("/Author"):
                    metadata["author"] = str(reader.metadata.get("/Author"))

            for page_num, page in enumerate(reader.pages):
                page_text = page.extract_text()
                if page_text:
                    # Agregar número de página como contexto
                    full_text.append(f"[Página {page_num + 1}]\n{page_text}")

            combined = "\n\n".join(full_text)
            logger.debug(f"PDF extraído: {len(combined)} caracteres, {metadata['page_count']} páginas.")
            return combined, metadata

        except Exception as e:
            logger.error(f"Error extrayendo PDF {filename}: {e}")
            raise

    def _extract_docx(self, file_path: str, filename: str) -> Tuple[str, dict]:
        """Extrae texto de un DOCX usando python-docx."""
        metadata = {"file_type": "docx", "filename": filename}

        try:
            doc = python_docx.Document(file_path)
            paragraphs = []

            for para in doc.paragraphs:
                text = para.text.strip()
                if text:
                    paragraphs.append(text)

            # Extraer texto de tablas
            for table in doc.tables:
                for row in table.rows:
                    row_texts = [cell.text.strip() for cell in row.cells if cell.text.strip()]
                    if row_texts:
                        paragraphs.append(" | ".join(row_texts))

            # Intentar obtener propiedades del documento
            try:
                core_props = doc.core_properties
                if core_props.title:
                    metadata["title"] = core_props.title
                if core_props.author:
                    metadata["author"] = core_props.author
            except Exception:
                pass

            combined = "\n\n".join(paragraphs)
            metadata["paragraph_count"] = len(paragraphs)
            logger.debug(f"DOCX extraído: {len(combined)} caracteres, {len(paragraphs)} párrafos.")
            return combined, metadata

        except Exception as e:
            logger.error(f"Error extrayendo DOCX {filename}: {e}")
            raise

    def get_supported_extensions(self) -> List[str]:
        """Retorna las extensiones de archivo soportadas."""
        return [".pdf", ".docx"]
