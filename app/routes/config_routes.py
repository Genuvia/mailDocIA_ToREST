"""
Rutas para ver y guardar la configuración funcional global.
La config se almacena como JSON en mdr_app_config (una sola fila).
Los campos de contraseña se preservan si se envían vacíos.
"""
import json
import logging

from fastapi import APIRouter, Depends, Form, Request
from fastapi.responses import RedirectResponse
from sqlalchemy.orm import Session

from app.auth import is_authenticated
from app.db import get_db
from app.dependencies import get_app_config_dict
from app.models import AppConfig
from app.services import audit_service
from app.utils.template_utils import flash, render

router = APIRouter()
logger = logging.getLogger(__name__)


def _auth_check(request: Request):
    if not is_authenticated(request):
        return RedirectResponse(url="/login", status_code=302)
    return None


@router.get("/config")
def config_page(request: Request, db: Session = Depends(get_db)):
    redirect = _auth_check(request)
    if redirect:
        return redirect
    config_data = get_app_config_dict(db)
    return render(request, "config.html", {
        "config": config_data,
        "config_json": json.dumps(config_data, ensure_ascii=False, indent=2),
    })


@router.post("/config")
def config_save(request: Request, db: Session = Depends(get_db), config_json: str = Form(...)):
    redirect = _auth_check(request)
    if redirect:
        return redirect

    try:
        new_config = json.loads(config_json)
    except json.JSONDecodeError as exc:
        flash(request, f"JSON inválido: {exc}", "danger")
        return RedirectResponse(url="/config", status_code=302)

    # Preservar contraseñas si se enviaron vacías
    old_config = get_app_config_dict(db)
    _preserve_passwords(new_config, old_config)

    row = db.query(AppConfig).first()
    if row:
        row.config_json = json.dumps(new_config, ensure_ascii=False)
    else:
        row = AppConfig(config_json=json.dumps(new_config, ensure_ascii=False))
        db.add(row)

    db.commit()
    audit_service.log_event(db, "config_saved", "app_config", row.id)
    logger.info("Configuración global guardada")
    flash(request, "Configuración guardada exitosamente.", "success")
    return RedirectResponse(url="/config", status_code=302)


def _preserve_passwords(new: dict, old: dict) -> None:
    """
    Si un campo de contraseña llega vacío en la nueva config,
    se preserva el valor anterior para no borrarlo accidentalmente.
    """
    password_paths = [
        ("mail_config", "imap_password"),
        ("smtp_config", "smtp_password"),
        ("api_config", "auth_config"),  # objeto completo, no tocar si viene vacío
    ]
    for section, key in password_paths:
        if section in new and key in new.get(section, {}):
            new_val = new[section].get(key, "")
            old_val = old.get(section, {}).get(key, "")
            if not new_val and old_val:
                new[section][key] = old_val
