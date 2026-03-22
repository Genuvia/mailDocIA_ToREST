"""
Rutas para el listado y detalle de jobs, y acciones de reproceso.
"""
import json
import logging
from datetime import datetime

from fastapi import APIRouter, Depends, Query, Request
from fastapi.responses import RedirectResponse
from sqlalchemy.orm import Session

from app.auth import is_authenticated
from app.db import get_db
from app.models import AuditLog, DocumentJob
from app.schemas import JobStatus
from app.services import job_service
from app.utils.datetime_utils import format_dt
from app.utils.json_utils import safe_loads
from app.utils.template_utils import flash, render

router = APIRouter()
logger = logging.getLogger(__name__)


def _auth_check(request: Request):
    if not is_authenticated(request):
        return RedirectResponse(url="/login", status_code=302)
    return None


_STATUS_GROUPS = {
    "error": [JobStatus.PROCESSING_ERROR, JobStatus.DELIVERY_ERROR, JobStatus.VALIDATION_ERROR],
    "success": [JobStatus.COMPLETED, JobStatus.COMPLETED_WITH_WARNINGS],
    "pending": [JobStatus.PENDING, JobStatus.PROCESSING],
    "duplicate": [JobStatus.DUPLICATE],
}


@router.get("/jobs")
def jobs_list(
    request: Request,
    db: Session = Depends(get_db),
    status: str = Query(default=""),
    status_group: str = Query(default=""),
    source_type: str = Query(default=""),
    search: str = Query(default=""),
    date_from: str = Query(default=""),
    date_to: str = Query(default=""),
    page: int = Query(default=1, ge=1),
):
    redirect = _auth_check(request)
    if redirect:
        return redirect

    per_page = 20
    query = db.query(DocumentJob)

    if status_group and status_group in _STATUS_GROUPS:
        query = query.filter(DocumentJob.status.in_(_STATUS_GROUPS[status_group]))
    elif status:
        query = query.filter(DocumentJob.status == status)
    if source_type:
        query = query.filter(DocumentJob.source_type == source_type)
    if search:
        query = query.filter(DocumentJob.uploaded_file_name.contains(search))
    if date_from:
        try:
            df = datetime.strptime(date_from, "%Y-%m-%d")
            query = query.filter(DocumentJob.created_at >= df)
        except ValueError:
            pass
    if date_to:
        try:
            dt = datetime.strptime(date_to, "%Y-%m-%d").replace(hour=23, minute=59, second=59)
            query = query.filter(DocumentJob.created_at <= dt)
        except ValueError:
            pass

    total = query.count()
    jobs = (
        query.order_by(DocumentJob.created_at.desc())
        .offset((page - 1) * per_page)
        .limit(per_page)
        .all()
    )

    total_pages = max(1, (total + per_page - 1) // per_page)

    return render(request, "jobs_list.html", {
        "jobs": jobs,
        "total": total,
        "page": page,
        "total_pages": total_pages,
        "status_filter": status,
        "status_group": status_group,
        "source_filter": source_type,
        "search": search,
        "date_from": date_from,
        "date_to": date_to,
        "JobStatus": JobStatus,
        "all_statuses": JobStatus.ALL,
    })


@router.get("/jobs/{job_id}")
def job_detail(request: Request, job_id: int, db: Session = Depends(get_db)):
    redirect = _auth_check(request)
    if redirect:
        return redirect

    job = db.get(DocumentJob, job_id)
    if not job:
        flash(request, f"Job {job_id} no encontrado.", "warning")
        return RedirectResponse(url="/jobs", status_code=302)

    audit_logs = (
        db.query(AuditLog)
        .filter(AuditLog.document_job_id == job_id)
        .order_by(AuditLog.created_at.asc())
        .all()
    )

    return render(request, "job_detail.html", {
        "job": job,
        "audit_logs": audit_logs,
        "generated_json_pretty": _pretty(job.generated_json),
        "final_payload_pretty": _pretty(job.final_payload_json),
        "validation_errors": safe_loads(job.validation_errors_json, []),
        "warnings": safe_loads(job.warnings_json, []),
        "format_dt": format_dt,
        "JobStatus": JobStatus,
    })


@router.post("/jobs/{job_id}/reprocess")
def reprocess(request: Request, job_id: int, db: Session = Depends(get_db)):
    redirect = _auth_check(request)
    if redirect:
        return redirect
    try:
        job_service.reprocess_full(job_id, db)
        flash(request, f"Job {job_id} reprocesado.", "success")
    except Exception as exc:
        logger.error("Error reprocesando job %d: %s", job_id, exc)
        flash(request, f"Error: {exc}", "danger")
    return RedirectResponse(url=f"/jobs/{job_id}", status_code=302)


@router.post("/jobs/{job_id}/regenerate-json")
def regenerate_json(request: Request, job_id: int, db: Session = Depends(get_db)):
    redirect = _auth_check(request)
    if redirect:
        return redirect
    try:
        job_service.regenerate_json(job_id, db)
        flash(request, f"JSON del job {job_id} regenerado.", "success")
    except Exception as exc:
        logger.error("Error regenerando JSON job %d: %s", job_id, exc)
        flash(request, f"Error: {exc}", "danger")
    return RedirectResponse(url=f"/jobs/{job_id}", status_code=302)


@router.post("/jobs/{job_id}/resend-api")
def resend_api(request: Request, job_id: int, db: Session = Depends(get_db)):
    redirect = _auth_check(request)
    if redirect:
        return redirect
    try:
        job_service.resend_api(job_id, db)
        flash(request, f"Payload del job {job_id} reenviado a la API.", "success")
    except Exception as exc:
        logger.error("Error reenviando job %d: %s", job_id, exc)
        flash(request, f"Error: {exc}", "danger")
    return RedirectResponse(url=f"/jobs/{job_id}", status_code=302)


def _pretty(json_str: str | None) -> str:
    if not json_str:
        return ""
    try:
        return json.dumps(json.loads(json_str), ensure_ascii=False, indent=2)
    except Exception:
        return json_str or ""
