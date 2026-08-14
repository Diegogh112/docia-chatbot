# DocIA - Guía de Despliegue en Producción

## Arquitectura en producción

```
Usuarios (navegador)
        │
        ▼
┌───────────────────┐        ┌─────────────────────────┐
│  Vercel (gratis)  │──API──▶│  Railway (gratis/5$/mes) │
│  Frontend estático│        │  FastAPI + ChromaDB      │
│  CDN global       │        │  SQLite + Uploads        │
└───────────────────┘        └────────────┬────────────┘
                                          │
                                          ▼
                              ┌─────────────────────┐
                              │   Groq API (gratis) │
                              │   LLM inference     │
                              └─────────────────────┘
```

---

## Paso 1 — Subir el código a GitHub

Necesitas tener el código en un repositorio de GitHub para que Railway y Vercel puedan leerlo.

### 1.1 Crear cuenta en GitHub
Si no tienes una: https://github.com/signup

### 1.2 Instalar Git en Windows
Descarga desde https://git-scm.com/download/win e instala con opciones por defecto.

### 1.3 Crear repositorio en GitHub
1. Ir a https://github.com/new
2. Nombre del repositorio: `docia-chatbot` (o el que prefieras)
3. Visibilidad: **Private** (recomendado, tiene credenciales)
4. Clic en **Create repository**

### 1.4 Subir el código
Abre PowerShell en la carpeta del proyecto y ejecuta:

```powershell
cd C:\Gthub\Chatbot

git init
git add .
git commit -m "Initial commit - DocIA RAG Chatbot"
git branch -M main
git remote add origin https://github.com/TU_USUARIO/docia-chatbot.git
git push -u origin main
```

Reemplaza `TU_USUARIO` con tu usuario de GitHub.

---

## Paso 2 — Obtener Groq API Key (gratuita)

El backend en Railway usará Groq como LLM (Ollama no puede correr en Railway).

1. Ir a https://console.groq.com
2. Crear cuenta (puedes usar Google o GitHub)
3. Ir a **API Keys** en el menú lateral
4. Clic en **Create API Key**
5. Copiar la clave (empieza con `gsk_...`)
6. **Guardarla** en un lugar seguro, la necesitas en el Paso 3

Límites del tier gratuito de Groq:
- 14,400 requests/día
- 6,000 tokens/minuto
- Suficiente para uso organizacional normal

---

## Paso 3 — Desplegar el Backend en Railway

### 3.1 Crear cuenta en Railway
1. Ir a https://railway.app
2. Clic en **Login** → **Login with GitHub**
3. Autorizar Railway para acceder a tu GitHub

### 3.2 Crear nuevo proyecto
1. En el dashboard de Railway, clic en **New Project**
2. Seleccionar **Deploy from GitHub repo**
3. Buscar y seleccionar tu repositorio `docia-chatbot`
4. Railway detectará automáticamente que es un proyecto Python

### 3.3 Agregar volumen persistente (IMPORTANTE)
Sin esto, los documentos y la base de datos se borran en cada deploy.

1. En tu proyecto Railway, clic en el servicio desplegado
2. Ir a la pestaña **Volumes**
3. Clic en **Add Volume**
4. Mount path: `/data`
5. Clic en **Add**

Esto le dice a Railway que guarde los datos en `/data` de forma persistente.

### 3.4 Configurar variables de entorno
En Railway, ir a la pestaña **Variables** del servicio y agregar:

| Variable | Valor | Descripción |
|---|---|---|
| `AI_PROVIDER` | `groq` | Usar Groq en producción |
| `GROQ_API_KEY` | `gsk_tu_clave_aqui` | Tu API key de Groq |
| `GROQ_MODEL` | `llama3-8b-8192` | Modelo a usar |
| `ADMIN_USERNAME` | `admin` | Usuario del panel admin |
| `ADMIN_PASSWORD` | `tu_contraseña_segura` | **Cambiar esto** |
| `SECRET_KEY` | `una_cadena_aleatoria_larga` | Para tokens JWT |
| `RAILWAY_VOLUME_MOUNT_PATH` | `/data` | Path del volumen |
| `CHROMADB_MODE` | `embedded` | ChromaDB sin servidor |
| `LOG_LEVEL` | `INFO` | Nivel de logs |

Para generar `SECRET_KEY`, usa cualquier generador online o:
```
openssl rand -hex 32
```
Ejemplo: `a3f8d2e1c4b7a9f0e3d2c1b4a7f8e9d0c3b6a9f2e5d8c1b4a7f0e3d6c9b2a5`

### 3.5 Verificar el deploy
1. Railway construye e inicia automáticamente
2. Ir a la pestaña **Deployments** → ver logs
3. Esperar a que aparezca `Application startup complete`
4. Ir a **Settings** → **Domains** → copiar la URL pública
   - Ejemplo: `https://docia-chatbot-production.up.railway.app`

### 3.6 Verificar que el backend responde
Abre en el navegador:
```
https://docia-chatbot-production.up.railway.app/api/health
```
Debe responder:
```json
{"status": "ok", "ai_provider": {"configured": "groq", ...}}
```

---

## Paso 4 — Desplegar el Frontend en Vercel

### 4.1 Crear cuenta en Vercel
1. Ir a https://vercel.com
2. Clic en **Sign Up** → **Continue with GitHub**
3. Autorizar Vercel

### 4.2 Importar el proyecto
1. En el dashboard de Vercel, clic en **Add New Project**
2. Seleccionar tu repositorio `docia-chatbot`
3. En **Framework Preset** seleccionar **Other**
4. En **Root Directory** escribir `frontend`
5. Clic en **Deploy**

### 4.3 Verificar el deploy
Vercel te dará una URL del tipo:
```
https://docia-chatbot.vercel.app
```

Abre esa URL y verás el chat. Todavía no responde porque no sabe la URL del backend.

---

## Paso 5 — Conectar Frontend con Backend

Este paso es el más importante. El frontend necesita saber la URL del backend de Railway.

### Opción A — Desde el panel de administración (más fácil)

1. Abrir `https://docia-chatbot.vercel.app/admin`
2. Ingresar credenciales (las que configuraste en Railway)
3. En el menú lateral, ir a **Conexión Backend**
4. Pegar la URL de Railway: `https://docia-chatbot-production.up.railway.app`
5. Clic en **Probar** → debe aparecer "Conexión exitosa"
6. Clic en **Guardar URL**

Esta URL se guarda en el `localStorage` del navegador. Cada usuario que acceda desde un nuevo dispositivo debe hacer este paso una vez, O puedes configurarlo de forma permanente con la Opción B.

### Opción B — Variable de entorno en Vercel (permanente, recomendado)

1. En el dashboard de Vercel, ir a tu proyecto
2. Ir a **Settings** → **Environment Variables**
3. Agregar:
   - Name: `NEXT_PUBLIC_BACKEND_URL`
   - Value: `https://docia-chatbot-production.up.railway.app`
4. Ir a **Deployments** → **Redeploy** (para que aplique la variable)

Luego actualizar `frontend/index.html` y `frontend/admin.html` para leer esa variable. Agregar antes del `</head>`:

```html
<script>
  // Inyectado por Vercel en build time
  window._env = { BACKEND_URL: "https://docia-chatbot-production.up.railway.app" };
</script>
```

Reemplaza la URL con la tuya real. Haz commit y push:
```powershell
git add frontend/index.html frontend/admin.html
git commit -m "Set production backend URL"
git push
```

Vercel redespliega automáticamente.

---

## Paso 6 — Primer uso en producción

1. Abrir `https://docia-chatbot.vercel.app/admin`
2. Login con tus credenciales
3. Ir a **Subir Documento**
4. Subir un PDF o DOCX
5. Esperar a que el estado cambie a **Indexado** (refresca la sección Documentos)
6. Ir al chat en `https://docia-chatbot.vercel.app`
7. Hacer una pregunta sobre el documento

---

## Resumen de URLs en producción

| Recurso | URL |
|---|---|
| Chat de usuario | `https://docia-chatbot.vercel.app` |
| Panel admin | `https://docia-chatbot.vercel.app/admin` |
| API Backend | `https://docia-chatbot-production.up.railway.app/api` |
| Docs API | `https://docia-chatbot-production.up.railway.app/api/docs` |

---

## Costos

| Servicio | Tier gratuito | Límite |
|---|---|---|
| Vercel | ✅ Gratis | 100GB bandwidth/mes |
| Railway | ✅ Gratis | 500 horas/mes (~21 días) |
| Railway Hobby | $5/mes | Sin límite de horas |
| Groq | ✅ Gratis | 14,400 req/día |

> Para uso continuo 24/7 se recomienda Railway Hobby ($5/mes).  
> El tier gratuito de Railway "duerme" el servicio si no hay tráfico por un tiempo.

---

## Actualizar la aplicación

Cuando hagas cambios al código:

```powershell
git add .
git commit -m "Descripción del cambio"
git push
```

Railway y Vercel detectan el push y redesplegan automáticamente en 2-3 minutos.

---

## Backup de datos en producción

Los documentos y la base de datos están en el volumen de Railway (`/data`).  
Para hacer backup, desde Railway CLI:

```bash
# Instalar Railway CLI
npm install -g @railway/cli

# Login
railway login

# Conectar al proyecto
railway link

# Ejecutar backup
railway run bash scripts/backup.sh
```

O desde el panel de Railway: **Volumes** → **Download**.
