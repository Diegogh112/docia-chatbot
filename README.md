# 🤖 DocIA - Plataforma RAG de Documentación Interna

Plataforma web de **Retrieval Augmented Generation (RAG)** para consultar documentación interna mediante lenguaje natural. Disponible 24/7 en la nube o ejecutable localmente en Windows sin Docker.

**100% gratuita · Sin suscripciones · Funciona offline con Ollama**

---

## Modos de operación

| Modo | Frontend | Backend | IA | Disponibilidad |
|------|----------|---------|-----|----------------|
| **Local** | `localhost:8080` | Python local | Ollama (offline) | Solo cuando el PC está encendido |
| **Producción** | Vercel (gratis) | Railway (gratis) | Groq API (gratis) | 24/7 desde cualquier dispositivo |

---

## Inicio rápido — Local (Windows)

```bat
REM 1. Instalar dependencias Python
scripts\install_local.bat

REM 2. Instalar Ollama desde https://ollama.com/download
REM    Luego descargar los modelos:
scripts\download_models.bat

REM 3. Iniciar la aplicación
scripts\start_local.bat
```

Abre automáticamente: **http://localhost:8080**  
Panel admin: **http://localhost:8080/admin** · usuario: `admin` · contraseña: `admin1234`

---

## Despliegue en producción (Railway + Vercel)

Ver **[docs/DEPLOY.md](docs/DEPLOY.md)** para la guía paso a paso completa.

Resumen:
1. Subir el código a GitHub
2. Conectar Railway al repo → desplegar el backend
3. Conectar Vercel al repo → desplegar el frontend
4. Configurar variables de entorno en Railway
5. Ingresar la URL de Railway en el panel admin → sección "Conexión Backend"

---

## Estructura del proyecto

```
Chatbot/
├── backend/                   # FastAPI + servicios RAG
│   ├── app/
│   │   ├── api/routes/        # chat, documents, admin, health
│   │   ├── core/              # config, database, security, logging
│   │   └── services/          # RAG, vector store, AI providers, indexing
│   ├── main.py                # Entry point del backend
│   └── requirements.txt
├── frontend/                  # HTML5 + Bootstrap 5 + JS Vanilla
│   ├── index.html             # Chat de usuario
│   ├── admin.html             # Panel de administración
│   ├── css/
│   └── js/
├── config/
│   └── config.json            # Configuración local
├── scripts/                   # Scripts Windows: install, start, models
├── docs/                      # Guías de instalación y despliegue
├── main.py                    # Entry point raíz (Railway/Render)
├── railway.json               # Configuración Railway
├── vercel.json                # Configuración Vercel
└── nixpacks.toml              # Build config Railway
```

---

## Stack tecnológico

| Capa | Local | Producción |
|------|-------|------------|
| Frontend | FastAPI sirve HTML estático | Vercel (CDN global) |
| Backend | Python + FastAPI | Railway |
| Base de datos | SQLite local | SQLite en Railway Volume |
| Vector DB | ChromaDB embebido | ChromaDB embebido en Railway Volume |
| Embeddings | nomic-embed-text (Ollama) | sentence-transformers (local en Railway) |
| LLM | Ollama (qwen3/llama3.1/mistral) | Groq API (llama3-8b-8192) |

---

## Configuración

Editar `config/config.json` para modo local:

```json
{
  "ai_provider": "ollama",
  "ollama": { "model": "qwen3" },
  "groq":   { "api_key": "gsk_..." },
  "admin":  { "username": "admin", "password": "tu_contraseña" }
}
```

En Railway se configura todo con variables de entorno (sin tocar archivos).
