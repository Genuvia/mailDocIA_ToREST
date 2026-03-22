"""
Punto de entrada de la aplicación FastAPI.
Registra middleware, routers y eventos de startup.
"""
import logging
import os
from pathlib import Path

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles
from starlette.middleware.sessions import SessionMiddleware

from app.config import settings, BASE_DIR

# Configurar logging antes de importar rutas
_logs_path = settings.logs_path
_logs_path.mkdir(parents=True, exist_ok=True)

logging.basicConfig(
    level=logging.DEBUG if settings.debug else logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
    handlers=[
        logging.StreamHandler(),
        logging.FileHandler(str(_logs_path / "app.log"), encoding="utf-8"),
    ],
)
logger = logging.getLogger(__name__)

# Importar routers después de configurar logging
from app.routes import (
    auth_routes,
    dashboard_routes,
    config_routes,
    jobs_routes,
    manual_test_routes,
    mail_routes,
    pdfs_routes,
)

app = FastAPI(
    title=settings.app_name,
    docs_url=None,    # deshabilitar Swagger en producción
    redoc_url=None,
)

# ── Middleware ────────────────────────────────────────────────────────────────
app.add_middleware(
    SessionMiddleware,
    secret_key=settings.session_secret,
    session_cookie="mdr_session",
    max_age=86400,        # 24 horas
    https_only=False,     # True en producción con HTTPS
    same_site="lax",
)

# ── Archivos estáticos ────────────────────────────────────────────────────────
static_dir = BASE_DIR / "static"
static_dir.mkdir(exist_ok=True)
app.mount("/static", StaticFiles(directory=str(static_dir)), name="static")

# ── Routers ───────────────────────────────────────────────────────────────────
app.include_router(auth_routes.router)
app.include_router(dashboard_routes.router)
app.include_router(config_routes.router)
app.include_router(jobs_routes.router)
app.include_router(manual_test_routes.router)
app.include_router(mail_routes.router)
app.include_router(pdfs_routes.router)


# ── Healthcheck ───────────────────────────────────────────────────────────────
@app.get("/health")
def health():
    return {"status": "ok"}


# ── Startup ───────────────────────────────────────────────────────────────────
@app.on_event("startup")
def on_startup():
    # Asegurar que los directorios de storage existen
    for p in [
        settings.attachments_path,
        settings.manual_uploads_path,
        settings.exported_json_path,
        settings.logs_path,
    ]:
        p.mkdir(parents=True, exist_ok=True)

    logger.info("=" * 60)
    logger.info("Iniciando %s en %s:%d", settings.app_name, settings.app_host, settings.app_port)
    logger.info("Debug: %s | Polling: %s", settings.debug, settings.polling_enabled)
    logger.info("=" * 60)


# ── Manejo de excepciones no capturadas ───────────────────────────────────────
@app.exception_handler(Exception)
async def generic_exception_handler(request: Request, exc: Exception):
    logger.error("Excepción no capturada en %s: %s", request.url.path, exc, exc_info=True)
    return JSONResponse(
        status_code=500,
        content={"error": "Error interno del servidor. Ver logs para detalle."},
    )
