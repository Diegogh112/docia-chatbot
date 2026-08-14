#!/bin/bash
# ═══════════════════════════════════════════════════════════════════════════
# setup_models.sh - Descarga los modelos necesarios en Ollama
# Uso: bash scripts/setup_models.sh
# ═══════════════════════════════════════════════════════════════════════════

set -e

OLLAMA_URL="${OLLAMA_URL:-http://localhost:11434}"

echo "╔══════════════════════════════════════════════════════╗"
echo "║     DocIA - Configuración de Modelos Ollama          ║"
echo "╚══════════════════════════════════════════════════════╝"
echo ""

# Verificar que Ollama esté activo
echo "→ Verificando conexión con Ollama en $OLLAMA_URL..."
max_attempts=10
attempt=0
until curl -s "$OLLAMA_URL/api/tags" > /dev/null 2>&1; do
    attempt=$((attempt + 1))
    if [ $attempt -ge $max_attempts ]; then
        echo "✗ No se puede conectar a Ollama. Asegúrese de que el servicio esté activo."
        exit 1
    fi
    echo "  Esperando Ollama ($attempt/$max_attempts)..."
    sleep 5
done
echo "✓ Ollama disponible."
echo ""

# Función para descargar modelo
pull_model() {
    local model=$1
    echo "→ Descargando modelo: $model"
    if docker exec rag-ollama ollama pull "$model"; then
        echo "✓ Modelo '$model' descargado."
    else
        echo "✗ Error descargando '$model'."
    fi
    echo ""
}

# Modelos requeridos
echo "Descargando modelo de embeddings (requerido)..."
pull_model "nomic-embed-text"

echo "Descargando modelo de chat (seleccione uno)..."
echo "  Opciones disponibles: qwen3, llama3.1, mistral"
echo ""

# Descargar el modelo configurado en config.json
if command -v python3 &> /dev/null; then
    CONFIGURED_MODEL=$(python3 -c "import json; c=json.load(open('config/config.json')); print(c.get('ollama',{}).get('model','qwen3'))" 2>/dev/null || echo "qwen3")
else
    CONFIGURED_MODEL="qwen3"
fi

echo "Modelo configurado: $CONFIGURED_MODEL"
pull_model "$CONFIGURED_MODEL"

echo "═══════════════════════════════════════════════════════"
echo "✓ Configuración de modelos completada."
echo ""
echo "Modelos disponibles:"
docker exec rag-ollama ollama list
