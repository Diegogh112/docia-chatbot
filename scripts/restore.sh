#!/bin/bash
# ═══════════════════════════════════════════════════════════════════════════
# restore.sh - Restauración de backup
# Uso: bash scripts/restore.sh <archivo_backup.tar.gz>
# ═══════════════════════════════════════════════════════════════════════════

set -e

BACKUP_FILE="$1"

if [ -z "$BACKUP_FILE" ] || [ ! -f "$BACKUP_FILE" ]; then
    echo "Uso: bash scripts/restore.sh <archivo_backup.tar.gz>"
    exit 1
fi

echo "╔══════════════════════════════════════════════════════╗"
echo "║          DocIA - Restauración de Backup              ║"
echo "╚══════════════════════════════════════════════════════╝"
echo ""
echo "Restaurando desde: $BACKUP_FILE"
echo ""
echo "⚠ ADVERTENCIA: Esto sobreescribirá los datos actuales."
read -p "¿Continuar? (s/N) " confirm
if [ "$confirm" != "s" ] && [ "$confirm" != "S" ]; then
    echo "Restauración cancelada."
    exit 0
fi

TEMP_DIR=$(mktemp -d)
echo "→ Extrayendo backup..."
tar xzf "$BACKUP_FILE" -C "$TEMP_DIR"
BACKUP_DIR=$(ls "$TEMP_DIR")
BACKUP_PATH="$TEMP_DIR/$BACKUP_DIR"

# Detener backend durante restauración
echo "→ Deteniendo backend..."
docker compose stop backend

# Restaurar SQLite
if [ -f "$BACKUP_PATH/app.db" ]; then
    echo "→ Restaurando base de datos..."
    docker cp "$BACKUP_PATH/app.db" rag-backend:/app/database/app.db
    echo "  ✓ Base de datos restaurada."
fi

# Restaurar uploads
if [ -f "$BACKUP_PATH/uploads.tar.gz" ]; then
    echo "→ Restaurando archivos de documentos..."
    docker run --rm \
        -v rag_uploads_data:/data \
        -v "$BACKUP_PATH":/backup \
        alpine sh -c "rm -rf /data/* && tar xzf /backup/uploads.tar.gz -C /data"
    echo "  ✓ Uploads restaurados."
fi

# Restaurar ChromaDB
if [ -f "$BACKUP_PATH/chromadb.tar.gz" ]; then
    echo "→ Restaurando ChromaDB..."
    docker compose stop chromadb
    docker run --rm \
        -v rag_chromadb_data:/data \
        -v "$BACKUP_PATH":/backup \
        alpine sh -c "rm -rf /data/* && tar xzf /backup/chromadb.tar.gz -C /data"
    docker compose start chromadb
    echo "  ✓ ChromaDB restaurado."
fi

# Restaurar config
if [ -d "$BACKUP_PATH/config" ]; then
    echo "→ Restaurando configuración..."
    cp -r "$BACKUP_PATH/config/." ./config/
    echo "  ✓ Configuración restaurada."
fi

# Reiniciar backend
echo "→ Reiniciando backend..."
docker compose start backend

# Limpiar temporal
rm -rf "$TEMP_DIR"

echo ""
echo "═══════════════════════════════════════════════════════"
echo "✓ Restauración completada exitosamente."
