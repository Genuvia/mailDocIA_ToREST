"""
Ruta para ejecutar el polling de mails manualmente desde la UI.
"""
import json
import logging

from fastapi import APIRouter, Depends, Request
from fastapi.responses import JSONResponse, RedirectResponse
from sqlalchemy.orm import Session

from app.auth import is_authenticated
from app.db import get_db
from app.dependencies import get_app_config_dict
from app.services import mail_service
from app.utils.template_utils import flash

router = APIRouter()
logger = logging.getLogger(__name__)


@router.post("/mail/poll-now")
def poll_now(request: Request, db: Session = Depends(get_db)):
    if not is_authenticated(request):
        return RedirectResponse(url="/login", status_code=302)

    app_config = get_app_config_dict(db)
    try:
        stats = mail_service.poll_inbox(app_config, db)
        msg = (
            f"Polling completado: {stats.get('mails_found', 0)} mails encontrados, "
            f"{stats.get('pdfs_saved', 0)} PDFs guardados, "
            f"{stats.get('jobs_created', 0)} jobs creados."
        )
        flash(request, msg, "success")
        if stats.get("errors", 0) > 0:
            flash(request, f"{stats['errors']} error(es) durante el procesamiento.", "warning")
        if stats.get("error_message"):
            flash(request, f"Error de conexión: {stats['error_message']}", "danger")
    except Exception as exc:
        logger.error("Error en poll manual: %s", exc)
        flash(request, f"Error al conectar al mail: {exc}", "danger")

    return RedirectResponse(url="/dashboard", status_code=302)
