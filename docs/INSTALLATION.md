# DocIA - Guía de Instalación y Despliegue

## Índice
1. [Requisitos previos](#1-requisitos-previos)
2. [Instalación en Windows](#2-instalación-en-windows)
3. [Instalación en Linux](#3-instalación-en-linux)
4. [Configuración de Ollama y modelos](#4-configuración-de-ollama-y-modelos)
5. [Configuración de Groq (alternativa)](#5-configuración-de-groq-alternativa)
6. [Primer acceso](#6-primer-acceso)
7. [Backup y restauración](#7-backup-y-restauración)
8. [Actualización](#8-actualización)
9. [Solución de problemas](#9-solución-de-problemas)

---

## 1. Requisitos previos

| Componente     | Versión mínima | Notas                          |
|----------------|----------------|--------------------------------|
| Docker         | 24.x           | Con Docker Compose v2          |
| RAM            | 8 GB           | 16 GB recomendados para qwen3  |
| Disco          | 20 GB libres   | Para modelos e índices         |
| CPU            | 4 núcleos      | 8+ recomendados                |
| GPU (opcional) | NVIDIA CUDA    | Acelera inferencia localmente  |

---

## 2. Instalación en Windows

### 2.1 Instalar Docker Desktop
1. Descargar desde https://www.docker.com/products/docker-desktop/
2. Instalar con WSL2 habilitado
3. Reiniciar el equipo
4. Verificar: `docker --version`

### 2.2 Clonar o copiar el proyecto
```cmd
cd C:\proyectos
REM Copiar la carpeta del proyecto aquí
cd Chatbot
```

### 2.3 Configurar variables de entorno
```cmd
copy .env.example .env
```
Editar `.env` con un editor de texto si se desea cambiar la clave secreta.

### 2.4 Levantar los servicios
```cmd
docker compose up -d
```
Primera ejecución: Docker descargará las imágenes (~2-3 GB). Puede tardar varios minutos.

### 2.5 Verificar que los servicios estén activos
```cmd
docker compose ps
```
Todos los servicios deben estar en estado `healthy` o `running`.

### 2.6 Descargar los modelos de IA
```cmd
scripts\setup_models.bat
```
Esto descarga `nomic-embed-text` (embeddings) y `qwen3` (chat).  
**Requiere conexión a Internet. Puede tardar 10-30 minutos según la conexión.**

### 2.7 Acceder a la aplicación
- **Chat de usuario:** http://localhost
- **Panel de administración:** http://localhost/admin
  - Usuario: `admin`
  - Contraseña: `admin1234`

---

## 3. Instalación en Linux

### 3.1 Instalar Docker y Docker Compose
```bash
# Ubuntu/Debian
curl -fsSL https://get.docker.com | sudo bash
sudo usermod -aG docker $USER
newgrp docker

# Verificar
docker --version
docker compose version
```

### 3.2 Obtener el proyecto
```bash
cd /opt
# Copiar la carpeta del proyecto aquí
cd Chatbot
```

### 3.3 Configurar entorno
```bash
cp .env.example .env
# Editar con nano o vim si es necesario
nano .env
```

### 3.4 Levantar servicios
```bash
docker compose up -d
```

### 3.5 Verificar estado
```bash
docker compose ps
docker compose logs -f backend
```

### 3.6 Descargar modelos
```bash
bash scripts/setup_models.sh
```

### 3.7 Configurar inicio automático (opcional)
```bash
# Crear servicio systemd
sudo tee /etc/systemd/system/rag-chatbot.service << 'EOF'
[Unit]
Description=RAG Chatbot
After=docker.service
Requires=docker.service

[Service]
Type=oneshot
RemainAfterExit=yes
WorkingDirectory=/opt/Chatbot
ExecStart=/usr/bin/docker compose up -d
ExecStop=/usr/bin/docker compose down
TimeoutStartSec=300

[Install]
WantedBy=multi-user.target
EOF

sudo systemctl enable rag-chatbot
sudo systemctl start rag-chatbot
```

---

## 4. Configuración de Ollama y modelos

### Modelos de embeddings (obligatorio)
```bash
docker exec rag-ollama ollama pull nomic-embed-text
```

### Modelos de chat (elegir uno)
```bash
# qwen3 - Recomendado, buen balance rendimiento/calidad
docker exec rag-ollama ollama pull qwen3

# llama3.1 - Alternativa popular
docker exec rag-ollama ollama pull llama3.1

# mistral - Más ligero, bueno para hardware limitado
docker exec rag-ollama ollama pull mistral
```

### Cambiar modelo activo
Editar `config/config.json`:
```json
{
  "ollama": {
    "model": "llama3.1"
  }
}
```
O desde el panel de administración → Configuración.

### Soporte GPU (NVIDIA)
Descomentar las líneas GPU en `docker-compose.yml`:
```yaml
deploy:
  resources:
    reservations:
      devices:
        - driver: nvidia
          count: all
          capabilities: [gpu]
```
Luego: `docker compose up -d --force-recreate ollama`

---

## 5. Configuración de Groq (alternativa)

Groq ofrece una API gratuita con límite de tokens por minuto.

### 5.1 Obtener API Key
1. Crear cuenta en https://console.groq.com
2. Ir a "API Keys" → "Create API Key"
3. Copiar la clave (comienza con `gsk_`)

### 5.2 Configurar en la aplicación
**Opción A - Archivo .env:**
```
GROQ_API_KEY=gsk_tu_clave_aqui
AI_PROVIDER=groq
```
Reiniciar: `docker compose restart backend`

**Opción B - Panel de administración:**
1. Ir a http://localhost/admin
2. Sección "Configuración"
3. Cambiar proveedor a "Groq"
4. Ingresar API Key
5. Guardar

### 5.3 Modelos Groq disponibles (gratuitos)
- `llama3-8b-8192` - Rápido, contexto 8K
- `llama3-70b-8192` - Mayor calidad
- `mixtral-8x7b-32768` - Mayor contexto (32K)
- `gemma2-9b-it` - Google Gemma

---

## 6. Primer acceso

### Acceso como usuario
1. Abrir http://localhost
2. Escribir una pregunta en el campo de texto
3. Presionar Enter o el botón enviar
4. Si no hay documentos, el sistema responderá que no tiene información

### Acceso como administrador
1. Abrir http://localhost/admin
2. Ingresar credenciales (por defecto: admin / admin1234)
3. **Cambiar la contraseña** en `config/config.json`:
   ```json
   "admin": {
     "username": "admin",
     "password": "tu_nueva_contraseña"
   }
   ```
4. Reiniciar backend: `docker compose restart backend`

### Subir documentos
1. Panel Admin → "Subir Documento"
2. Arrastrar o seleccionar PDF/DOCX
3. Clic en "Subir e Indexar"
4. Esperar a que el estado cambie a "Indexado"
5. Ya puede hacer preguntas sobre el documento

---

## 7. Backup y restauración

### Crear backup
```bash
# Linux
bash scripts/backup.sh ./backups

# Windows (PowerShell)
# Crear backup manualmente con docker cp
docker cp rag-backend:/app/database/app.db ./backups/app.db
```

### Restaurar backup
```bash
bash scripts/restore.sh ./backups/rag_backup_20240101_120000.tar.gz
```

### Datos que se respaldan
- `app.db` - Base de datos SQLite (documentos, sesiones, chunks)
- `uploads.tar.gz` - Archivos PDF/DOCX originales
- `chromadb.tar.gz` - Vectores de embeddings
- `config/` - Configuración del sistema

---

## 8. Actualización

```bash
# Detener servicios
docker compose down

# Hacer backup primero (recomendado)
bash scripts/backup.sh ./backups

# Actualizar código fuente (reemplazar archivos)
# ...

# Reconstruir imágenes
docker compose build --no-cache backend

# Levantar con nueva versión
docker compose up -d
```

---

## 9. Solución de problemas

### El backend no inicia
```bash
docker compose logs backend --tail=50
```
Verificar que ChromaDB esté `healthy` antes de que el backend arranque.

### Ollama no responde
```bash
docker compose logs ollama --tail=30
# Verificar modelo descargado
docker exec rag-ollama ollama list
```

### Error de embeddings
Verificar que `nomic-embed-text` esté descargado:
```bash
docker exec rag-ollama ollama list | grep nomic
```

### Documento queda en estado "error"
```bash
docker compose logs backend | grep ERROR
```
Causas comunes: PDF protegido con contraseña, DOCX dañado, archivo vacío.

### Puerto 80 ocupado
Cambiar en `docker-compose.yml`:
```yaml
frontend:
  ports:
    - "8090:80"   # Usar puerto 8090
```

### Reiniciar todo desde cero
```bash
docker compose down -v   # ⚠ Elimina TODOS los datos
docker compose up -d
bash scripts/setup_models.sh
```
