"""
Detección de duplicados por SHA-256 del archivo PDF.
"""
import logging

from sqlalchemy.orm import Session

from app.models import DocumentJob

logger = logging.getLogger(__name__)


def find_duplicate(db: Session, sha256_hash: str, current_job_id: int | None = None) -> DocumentJob | None:
    """
    Busca un job exitoso previo con el mismo hash.
    Retorna el job original si existe, None en caso contrario.
    """
    query = db.query(DocumentJob).filter(
        DocumentJob.sha256_hash == sha256_hash,
        DocumentJob.status.in_(["completed", "completed_with_warnings"]),
    )
    if current_job_id is not None:
        query = query.filter(DocumentJob.id != current_job_id)
    return query.order_by(DocumentJob.id.asc()).first()


def is_duplicate(db: Session, sha256_hash: str, current_job_id: int | None = None) -> bool:
    """Retorna True si ya existe un job exitoso con ese hash."""
    return find_duplicate(db, sha256_hash, current_job_id) is not None
