"""
Dependencias de FastAPI reutilizables.
"""
from fastapi import Request
from fastapi.responses import RedirectResponse
from sqlalchemy.orm import Session

from app.auth import is_authenticated
from app.db import get_db  # re-export para uso en rutas


def require_auth(request: Request):
    """
    Dependency que redirige a /login si la sesión no está activa.
    Usarlo en rutas protegidas: dependencies=[Depends(require_auth)]
    """
    if not is_authenticated(request):
        return RedirectResponse(url="/login", status_code=302)
    return None


def get_app_config_dict(db: Session) -> dict:
    """
    Carga la configuración funcional desde la BD.
    Retorna el dict de DEFAULT_APP_CONFIG si no hay fila guardada.
    """
    import json
    from app.models import AppConfig
    from app.schemas import DEFAULT_APP_CONFIG

    row = db.query(AppConfig).first()
    if row and row.config_json:
        try:
            return json.loads(row.config_json)
        except Exception:
            pass
    return DEFAULT_APP_CONFIG.copy()
