"""
Autenticación: login/logout con password único global (bcrypt).
La sesión se guarda en cookie firmada con itsdangerous (SessionMiddleware).
"""
import logging

import bcrypt
from fastapi import Request

from app.config import settings

logger = logging.getLogger(__name__)

SESSION_KEY = "authenticated"


def verify_password(plain: str) -> bool:
    """Compara el password ingresado contra el hash en config.ini."""
    try:
        return bcrypt.checkpw(plain.encode("utf-8"), settings.password_hash.encode("utf-8"))
    except Exception:
        return False


def login(request: Request, password: str) -> bool:
    """Intenta loguear. Retorna True si ok, False si falla."""
    if verify_password(password):
        request.session[SESSION_KEY] = True
        logger.info("Login exitoso desde %s", request.client.host if request.client else "unknown")
        return True
    logger.warning("Login fallido desde %s", request.client.host if request.client else "unknown")
    return False


def logout(request: Request) -> None:
    """Cierra la sesión."""
    request.session.clear()
    logger.info("Logout")


def is_authenticated(request: Request) -> bool:
    """Retorna True si hay sesión activa."""
    return bool(request.session.get(SESSION_KEY))
