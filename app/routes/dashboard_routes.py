import json
from datetime import datetime, timedelta

from fastapi import APIRouter, Depends, Request
from fastapi.responses import RedirectResponse
from sqlalchemy import func
from sqlalchemy.orm import Session

from app.auth import is_authenticated
from app.db import get_db
from app.models import DocumentJob, IncomingEmail
from app.schemas import JobStatus
from app.utils.template_utils import render

router = APIRouter()


def _auth_check(request: Request):
    if not is_authenticated(request):
        return RedirectResponse(url="/login", status_code=302)
    return None


@router.get("/")
def root(request: Request):
    redirect = _auth_check(request)
    if redirect:
        return redirect
    return RedirectResponse(url="/dashboard", status_code=302)


@router.get("/dashboard")
def dashboard(request: Request, db: Session = Depends(get_db)):
    redirect = _auth_check(request)
    if redirect:
        return redirect

    total_jobs = db.query(DocumentJob).count()
    success_jobs = db.query(DocumentJob).filter(
        DocumentJob.status.in_([JobStatus.COMPLETED, JobStatus.COMPLETED_WITH_WARNINGS])
    ).count()
    error_jobs = db.query(DocumentJob).filter(
        DocumentJob.status.in_([JobStatus.PROCESSING_ERROR, JobStatus.DELIVERY_ERROR, JobStatus.VALIDATION_ERROR])
    ).count()
    duplicate_jobs = db.query(DocumentJob).filter(
        DocumentJob.status == JobStatus.DUPLICATE
    ).count()

    pending_jobs = db.query(DocumentJob).filter(
        DocumentJob.status.in_([JobStatus.PENDING, JobStatus.PROCESSING])
    ).count()

    recent_jobs = (
        db.query(DocumentJob)
        .order_by(DocumentJob.created_at.desc())
        .limit(10)
        .all()
    )
    recent_mails = (
        db.query(IncomingEmail)
        .order_by(IncomingEmail.created_at.desc())
        .limit(10)
        .all()
    )

    # Data for charts
    today = datetime.utcnow().date()
    daily_labels = []
    daily_counts = []
    for i in range(6, -1, -1):
        d = today - timedelta(days=i)
        cnt = db.query(DocumentJob).filter(
            func.date(DocumentJob.created_at) == d
        ).count()
        daily_labels.append(d.strftime("%d/%m"))
        daily_counts.append(cnt)

    status_chart = {
        "labels": ["Exitosos", "Con error", "Duplicados", "Pendientes"],
        "data": [success_jobs, error_jobs, duplicate_jobs, pending_jobs],
        "colors": ["#198754", "#dc3545", "#6c757d", "#ffc107"],
    }

    return render(request, "dashboard.html", {
        "total_jobs": total_jobs,
        "success_jobs": success_jobs,
        "error_jobs": error_jobs,
        "duplicate_jobs": duplicate_jobs,
        "pending_jobs": pending_jobs,
        "recent_jobs": recent_jobs,
        "recent_mails": recent_mails,
        "JobStatus": JobStatus,
        "daily_labels_json": json.dumps(daily_labels),
        "daily_counts_json": json.dumps(daily_counts),
        "status_chart_json": json.dumps(status_chart),
        "success_rate": round(success_jobs / total_jobs * 100) if total_jobs else 0,
    })
