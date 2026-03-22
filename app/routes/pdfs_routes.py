"""
Visor de PDFs almacenados en storage/attachments y storage/manual_uploads.
"""
import logging
from pathlib import Path

from fastapi import APIRouter, Depends, Request
from fastapi.responses import FileResponse, RedirectResponse
from sqlalchemy.orm import Session

from app.auth import is_authenticated
from app.config import settings
from app.db import get_db
from app.models import DocumentJob
from app.utils.template_utils import flash, render

router = APIRouter()
logger = logging.getLogger(__name__)

_FOLDERS = {
    "attachments": settings.attachments_path,
    "manual": settings.manual_uploads_path,
}


def _auth_check(request: Request):
    if not is_authenticated(request):
        return RedirectResponse(url="/login", status_code=302)
    return None


def _list_pdfs(folder: Path) -> list[dict]:
    if not folder.exists():
        return []
    files = []
    for f in sorted(folder.glob("*.pdf"), key=lambda x: x.stat().st_mtime, reverse=True):
        stat = f.stat()
        files.append({
            "name": f.name,
            "size_kb": round(stat.st_size / 1024, 1),
            "mtime": stat.st_mtime,
        })
    return files


@router.get("/pdfs")
def pdfs_list(request: Request, db: Session = Depends(get_db)):
    redirect = _auth_check(request)
    if redirect:
        return redirect

    attachments = _list_pdfs(settings.attachments_path)
    manual = _list_pdfs(settings.manual_uploads_path)

    # Build a map: storage_path → job_id for quick lookup
    jobs = db.query(
        DocumentJob.id,
        DocumentJob.uploaded_storage_path,
        DocumentJob.status,
        DocumentJob.uploaded_file_name,
    ).all()
    path_to_job = {j.uploaded_storage_path: j for j in jobs if j.uploaded_storage_path}

    def enrich(files, folder_key):
        folder_path = _FOLDERS[folder_key]
        for f in files:
            full_path = str(folder_path / f["name"])
            f["folder"] = folder_key
            f["job"] = path_to_job.get(full_path)
        return files

    return render(request, "pdfs.html", {
        "attachments": enrich(attachments, "attachments"),
        "manual": enrich(manual, "manual"),
        "total": len(attachments) + len(manual),
    })


@router.get("/pdfs/download/{folder}/{filename}")
def pdf_download(
    request: Request,
    folder: str,
    filename: str,
    inline: bool = False,
):
    redirect = _auth_check(request)
    if redirect:
        return redirect

    if folder not in _FOLDERS:
        flash(request, "Carpeta inválida.", "danger")
        return RedirectResponse(url="/pdfs", status_code=302)

    # Sanitize: only allow the filename, no path traversal
    safe_name = Path(filename).name
    if not safe_name.endswith(".pdf"):
        flash(request, "Solo se permiten archivos PDF.", "danger")
        return RedirectResponse(url="/pdfs", status_code=302)

    file_path = _FOLDERS[folder] / safe_name
    if not file_path.exists():
        flash(request, f"Archivo no encontrado: {safe_name}", "warning")
        return RedirectResponse(url="/pdfs", status_code=302)

    disposition = "inline" if inline else "attachment"
    return FileResponse(
        path=str(file_path),
        media_type="application/pdf",
        filename=safe_name,
        headers={"Content-Disposition": f"{disposition}; filename=\"{safe_name}\""},
    )
