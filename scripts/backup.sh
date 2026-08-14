#!/bin/bash
# ═══════════════════════════════════════════════════════════════════════════
# backup.sh - Backup completo de datos de la aplicación
# Uso: bash scripts/backup.sh [directorio_destino]
# ═══════════════════════════════════════════════════════════════════════════

set -e

BACKUP_DIR="${1:-./backups}"
TIMESTAMP=$(date +%Y%m%d_%H%M%S)
BACKUP_NAME="rag_backup_$TIMESTAMP"
BACKUP_PATH="$BACKUP_DIR/$BACKUP_NAME"

echo "╔══════════════════════════════════════════════════════╗"
echo "║           DocIA - Backup de Datos                    ║"
echo "╚══════════════════════════════════════════════════════╝"
echo ""
echo "Destino: $BACKUP_PATH"
echo ""

mkdir -p "$BACKUP_PATH"

# 1. Backup de base de datos SQLite
echo "→ Respaldando base de datos SQLite..."
docker cp rag-backend:/app/database/app.db "$BACKUP_PATH/app.db" 2>/dev/null && \
    echo "  ✓ app.db copiado." || echo "  ! No hay base de datos aún."

# 2. Backup de archivos subidos
echo "→ Respaldando archivos de documentos..."
docker run --rm \
    -v rag_uploads_data:/data \
    -v "$(realpath $BACKUP_PATH)":/backup \
    alpine tar czf /backup/uploads.tar.gz -C /data . && \
    echo "  ✓ uploads.tar.gz creado." || echo "  ! Error respaldando uploads."

# 3. Backup de ChromaDB
echo "→ Respaldando ChromaDB (vectores)..."
docker run --rm \
    -v rag_chromadb_data:/data \
    -v "$(realpath $BACKUP_PATH)":/backup \
    alpine tar czf /backup/chromadb.tar.gz -C /data . && \
    echo "  ✓ chromadb.tar.gz creado." || echo "  ! Error respaldando ChromaDB."

# 4. Backup de configuración
echo "→ Respaldando configuración..."
cp -r ./config "$BACKUP_PATH/config" && echo "  ✓ config copiado."

# 5. Crear manifiesto del backup
cat > "$BACKUP_PATH/manifest.json" << EOF
{
  "backup_date": "$(date -u +%Y-%m-%dT%H:%M:%SZ)",
  "backup_name": "$BACKUP_NAME",
  "contents": ["app.db", "uploads.tar.gz", "chromadb.tar.gz", "config/"]
}
EOF

# Comprimir todo el backup
echo ""
echo "→ Comprimiendo backup..."
tar czf "$BACKUP_DIR/$BACKUP_NAME.tar.gz" -C "$BACKUP_DIR" "$BACKUP_NAME"
rm -rf "$BACKUP_PATH"

BACKUP_SIZE=$(du -sh "$BACKUP_DIR/$BACKUP_NAME.tar.gz" | cut -f1)
echo ""
echo "═══════════════════════════════════════════════════════"
echo "✓ Backup completado: $BACKUP_DIR/$BACKUP_NAME.tar.gz ($BACKUP_SIZE)"
