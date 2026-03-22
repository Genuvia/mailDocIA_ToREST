"""
Prueba manual: upload de PDF desde UI, procesamiento y visualización de resultados.
"""
import json
import logging

from fastapi import APIRouter, Depends, Form, Request, UploadFile, File
from fastapi.responses import RedirectResponse
from sqlalchemy.orm import Session

from app.auth import is_authenticated
from app.config import settings
from app.db import get_db
from app.dependencies import get_app_config_dict
from app.services import job_service
from app.utils.file_utils import is_pdf, save_upload
from app.utils.hash_utils import sha256_bytes
from app.utils.json_utils import safe_loads
from app.utils.template_utils import flash, render

router = APIRouter()
logger = logging.getLogger(__name__)


def _auth_check(request: Request):
    if not is_authenticated(request):
        return RedirectResponse(url="/login", status_code=302)
    return None


@router.get("/manual-test")
def manual_test_page(request: Request, db: Session = Depends(get_db)):
    redirect = _auth_check(request)
    if redirect:
        return redirect
    app_config = get_app_config_dict(db)
    default_mode = app_config.get("general_options", {}).get("default_manual_send_mode", "simulate")
    allow_real = app_config.get("general_options", {}).get("allow_manual_real_send", True)
    return render(request, "manual_test.html", {
        "default_mode": default_mode,
        "allow_real": allow_real,
    })


@router.post("/manual-test")
async def manual_test_submit(
    request: Request,
    db: Session = Depends(get_db),
    pdf_file: UploadFile = File(...),
    send_mode: str = Form(default="simulate"),
    skip_duplicate: str = Form(default="false"),
    skip_audit: str = Form(default="false"),
):
    redirect = _auth_check(request)
    if redirect:
        return redirect

    app_config = get_app_config_dict(db)
    allow_real = app_config.get("general_options", {}).get("allow_manual_real_send", True)

    # Validar archivo
    if not pdf_file.filename or not pdf_file.filename.lower().endswith(".pdf"):
        flash(request, "Solo se aceptan archivos PDF.", "danger")
        return RedirectResponse(url="/manual-test", status_code=302)

    content = await pdf_file.read()

    # Validar tamaño
    max_mb = app_config.get("general_options", {}).get("max_pdf_size_mb", 20)
    if len(content) > max_mb * 1024 * 1024:
        flash(request, f"Archivo demasiado grande (máx {max_mb} MB).", "danger")
        return RedirectResponse(url="/manual-test", status_code=302)

    if not is_pdf(content):
        flash(request, "El archivo no es un PDF válido.", "danger")
        return RedirectResponse(url="/manual-test", status_code=302)

    # Guardar en disco
    storage_path = save_upload(content, settings.manual_uploads_path, pdf_file.filename)
    sha256 = sha256_bytes(content)

    # Determinar modo
    simulate = not (send_mode == "real" and allow_real)
    force_no_duplicate = skip_duplicate == "true"
    force_no_audit = skip_audit == "true"

    # Crear y correr job
    try:
        job = job_service.create_job_manual(
            file_name=pdf_file.filename,
            storage_path=str(storage_path),
            sha256=sha256,
            simulate=simulate,
            db=db,
        )
        job = job_service.run_pipeline(job.id, db, skip_duplicate=force_no_duplicate, skip_audit=force_no_audit)
    except Exception as exc:
        logger.error("Error en prueba manual: %s", exc)
        flash(request, f"Error al procesar el PDF: {exc}", "danger")
        return RedirectResponse(url="/manual-test", status_code=302)

    return RedirectResponse(url=f"/jobs/{job.id}", status_code=302)
