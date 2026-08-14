"""
Punto de entrada raíz para Railway/Render.
Redirige al main.py del backend agregando el path correcto al sistema.
"""
import sys
import os

# Agregar backend/ al path para que los imports funcionen
backend_path = os.path.join(os.path.dirname(__file__), "backend")
sys.path.insert(0, backend_path)

# Importar la app del backend
from main import app  # noqa: F401, E402

if __name__ == "__main__":
    import uvicorn
    port = int(os.environ.get("PORT", 8080))
    uvicorn.run("main:app", host="0.0.0.0", port=port, reload=False)
