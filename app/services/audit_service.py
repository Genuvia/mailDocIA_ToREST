"""
Servicio de auditoría: registra eventos importantes en mdr_audit_log.
"""
import json
import logging
from typing import Any

from sqlalchemy.orm import Session

from app.models import AuditLog

logger = logging.getLogger(__name__)


def log_event(
    db: Session,
    action: str,
    entity_type: str | None = None,
    entity_id: int | None = None,
    document_job_id: int | None = None,
    detail: dict[str, Any] | None = None,
) -> None:
    """
    Escribe una entrada en mdr_audit_log.
    No lanza excepciones para no interrumpir el flujo principal.
    """
    try:
        entry = AuditLog(
            entity_type=entity_type,
            entity_id=entity_id,
            document_job_id=document_job_id,
            action=action,
            detail_json=json.dumps(detail, ensure_ascii=False) if detail else None,
        )
        db.add(entry)
        db.commit()
        logger.debug("Audit: %s | %s#%s | job=%s", action, entity_type, entity_id, document_job_id)
    except Exception as exc:
        logger.error("Error escribiendo audit_log: %s", exc)
        db.rollback()
