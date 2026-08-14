"""
Punto de entrada raíz para Render.
Agrega backend/ al sys.path y expone la app como 'app' en este módulo.
"""
import sys
import os

# Insertar backend/ al path ANTES de cualquier import
_backend = os.path.join(os.path.dirname(os.path.abspath(__file__)), "backend")
if _backend not in sys.path:
    sys.path.insert(0, _backend)

# Cambiar cwd a backend/ para que rutas relativas resuelvan correctamente
os.chdir(_backend)

# Importar con alias para evitar el circular import (este archivo se llama main.py
# igual que backend/main.py, así que usamos importlib para ser explícitos)
import importlib.util as _ilu

_spec = _ilu.spec_from_file_location("backend_main", os.path.join(_backend, "main.py"))
_mod = _ilu.module_from_spec(_spec)
_spec.loader.exec_module(_mod)

# Exponer 'app' en este módulo para que uvicorn lo encuentre con "main:app"
app = _mod.app
