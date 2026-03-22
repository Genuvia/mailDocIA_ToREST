"""
Orquestador del pipeline de procesamiento de PDFs.
Coordina todos los servicios: extracción → LLM → validación → envío API → notificación.
"""
import json
import logging
from datetime import datetime
from pathlib import Path

from sqlalchemy.orm import Session

from app.models import DocumentJob, EmailAttachment, IncomingEmail
from app.schemas import JobStatus, JobStep, ExtractionMethod, SourceType, EventType
from app.utils.hash_utils import sha256_file
from app.utils.datetime_utils import utcnow
from app.dependencies import get_app_config_dict
from app.services import (
    pdf_service,
    ocr_service,
    llm_service,
    validation_service,
    payload_service,
    api_delivery_service,
    notification_service,
    duplicate_service,
    audit_service,
)

logger = logging.getLogger(__name__)


# ---------------------------------------------------------------------------
# Helpers internos
# ---------------------------------------------------------------------------

def _update_step(job: DocumentJob, step: str, db: Session) -> None:
    job.current_step = step
    db.commit()
    logger.debug("Job %d → paso: %s", job.id, step)


def _fail_job(job: DocumentJob, status: str, error: str, db: Session) -> None:
    job.status = status
    job.last_error = error[:2000]
    job.finished_at = utcnow()
    db.commit()
    logger.error("Job %d falló [%s]: %s", job.id, status, error)


# ---------------------------------------------------------------------------
# Creación de jobs
# ---------------------------------------------------------------------------

def create_job_from_attachment(
    attachment: EmailAttachment,
    incoming_email: IncomingEmail,
    db: Session,
) -> DocumentJob:
    """Crea un DocumentJob a partir de un adjunto de mail."""
    job = DocumentJob(
        source_type=SourceType.EMAIL,
        incoming_email_id=incoming_email.id,
        email_attachment_id=attachment.id,
        uploaded_file_name=attachment.file_name,
        uploaded_storage_path=attachment.storage_path,
        sha256_hash=attachment.sha256_hash,
        status=JobStatus.PENDING,
        current_step=JobStep.CREATED,
    )
    db.add(job)
    db.commit()
    audit_service.log_event(db, "job_created", "document_job", job.id, job.id,
                            {"source": "email", "filename": attachment.file_name})
    return job


def create_job_manual(
    file_name: str,
    storage_path: str,
    sha256: str,
    simulate: bool,
    db: Session,
) -> DocumentJob:
    """Crea un DocumentJob para un upload manual."""
    job = DocumentJob(
        source_type=SourceType.MANUAL,
        uploaded_file_name=file_name,
        uploaded_storage_path=storage_path,
        sha256_hash=sha256,
        status=JobStatus.PENDING,
        current_step=JobStep.CREATED,
        simulate=simulate,
    )
    db.add(job)
    db.commit()
    audit_service.log_event(db, "job_created_manual", "document_job", job.id, job.id,
                            {"filename": file_name, "simulate": simulate})
    return job


# ---------------------------------------------------------------------------
# Pipeline principal
# ---------------------------------------------------------------------------

def run_pipeline(job_id: int, db: Session, simulate: bool | None = None, skip_duplicate: bool = False, skip_audit: bool = False) -> DocumentJob:
    """
    Ejecuta el pipeline completo para un job.
    simulate=None → usa el valor guardado en el job.
    skip_duplicate=True → omite la verificación de SHA-256.
    skip_audit=True → no escribe entradas en mdr_audit_log.
    """
    job = db.get(DocumentJob, job_id)
    if not job:
        raise ValueError(f"Job {job_id} no encontrado")

    if simulate is not None:
        job.simulate = simulate
        db.commit()

    effective_simulate = job.simulate
    app_config = get_app_config_dict(db)

    job.status = JobStatus.PROCESSING
    job.started_at = utcnow()
    job.attempts_count = (job.attempts_count or 0) + 1
    job.last_error = None
    db.commit()

    logger.info("Iniciando pipeline job_id=%d simulate=%s skip_audit=%s", job_id, effective_simulate, skip_audit)

    def _audit(action, entity_type=None, entity_id=None, doc_job_id=None, detail=None):
        if not skip_audit:
            audit_service.log_event(db, action, entity_type, entity_id, doc_job_id, detail)

    # ── 1. Verificar duplicado ────────────────────────────────────────────────
    general = app_config.get("general_options", {})
    if not skip_duplicate and general.get("duplicate_detection_enabled", True) and job.sha256_hash:
        orig = duplicate_service.find_duplicate(db, job.sha256_hash, current_job_id=job.id)
        if orig:
            job.is_duplicate = True
            job.duplicate_of_job_id = orig.id
            _fail_job(job, JobStatus.DUPLICATE, f"Duplicado del job {orig.id}", db)
            _audit("duplicate_detected", "document_job", job.id, job.id, {"original_job_id": orig.id})
            notification_service.notify(job, EventType.DUPLICATE, app_config, db)
            return job

    # ── 2. Extracción de texto ────────────────────────────────────────────────
    _update_step(job, JobStep.EXTRACTING_TEXT, db)
    pdf_path = job.uploaded_storage_path
    if not pdf_path or not Path(pdf_path).exists():
        _fail_job(job, JobStatus.PROCESSING_ERROR, f"Archivo no encontrado: {pdf_path}", db)
        notification_service.notify(job, EventType.PROCESSING_ERROR, app_config, db)
        return job

    extraction = pdf_service.extract_text(pdf_path)
    _audit("text_extracted", "document_job", job.id, job.id,
           {"method": extraction.method, "chars": extraction.char_count})

    # ── 3. OCR si el texto no es usable ─────────────────────────────────────
    if not extraction.usable:
        logger.info("Texto directo no usable, intentando OCR (job %d)", job_id)
        _update_step(job, JobStep.OCR, db)
        extraction = ocr_service.extract_text(pdf_path)
        _audit("ocr_executed", "document_job", job.id, job.id,
               {"chars": extraction.char_count, "usable": extraction.usable})

    if not extraction.text.strip():
        _fail_job(job, JobStatus.PROCESSING_ERROR,
                  "No se pudo extraer texto del PDF (ni directo ni OCR)", db)
        notification_service.notify(job, EventType.PROCESSING_ERROR, app_config, db)
        return job

    job.extracted_text = extraction.text
    job.text_extraction_method = extraction.method
    db.commit()

    # ── 4. Llamada al LLM ────────────────────────────────────────────────────
    _update_step(job, JobStep.CALLING_LLM, db)
    try:
        prompt, raw_response, parsed_json, llm_error = llm_service.process(
            extraction.text, app_config
        )
    except Exception as exc:
        _fail_job(job, JobStatus.PROCESSING_ERROR, f"Error LLM: {exc}", db)
        notification_service.notify(job, EventType.PROCESSING_ERROR, app_config, db)
        return job

    job.llm_prompt = prompt
    job.llm_raw_response = raw_response
    db.commit()

    if llm_error or parsed_json is None:
        _fail_job(job, JobStatus.PROCESSING_ERROR,
                  f"LLM no devolvió JSON válido: {llm_error}", db)
        notification_service.notify(job, EventType.PROCESSING_ERROR, app_config, db)
        return job

    job.generated_json = json.dumps(parsed_json, ensure_ascii=False)
    db.commit()
    _audit("llm_completed", "document_job", job.id, job.id,
           {"json_keys": list(parsed_json.keys()) if isinstance(parsed_json, dict) else []})

    # ── 5. Validación ────────────────────────────────────────────────────────
    _update_step(job, JobStep.VALIDATING_JSON, db)
    output_schema = app_config.get("output_schema", {})
    val_result = validation_service.validate(parsed_json, output_schema)

    job.validation_errors_json = json.dumps(val_result.errors, ensure_ascii=False)
    job.warnings_json = json.dumps(val_result.warnings, ensure_ascii=False)
    db.commit()

    if not val_result.is_valid:
        _fail_job(job, JobStatus.VALIDATION_ERROR,
                  f"Validación fallida: {val_result.errors[:3]}", db)
        notification_service.notify(job, EventType.VALIDATION_ERROR, app_config, db)
        return job

    # ── 6. Construir payload ──────────────────────────────────────────────────
    _update_step(job, JobStep.BUILDING_PAYLOAD, db)
    try:
        final_payload = payload_service.build(parsed_json, app_config)
        job.final_payload_json = json.dumps(final_payload, ensure_ascii=False)
        db.commit()
    except Exception as exc:
        _fail_job(job, JobStatus.PROCESSING_ERROR, f"Error construyendo payload: {exc}", db)
        notification_service.notify(job, EventType.PROCESSING_ERROR, app_config, db)
        return job

    # ── 7. Envío a API ───────────────────────────────────────────────────────
    _update_step(job, JobStep.SENDING_API, db)
    delivery = api_delivery_service.send(final_payload, app_config, simulate=effective_simulate)

    job.api_response_status = delivery.status_code
    job.api_response_body = delivery.body
    db.commit()

    if not delivery.success and not effective_simulate:
        _fail_job(job, JobStatus.DELIVERY_ERROR,
                  delivery.error or f"HTTP {delivery.status_code}", db)
        notification_service.notify(job, EventType.DELIVERY_ERROR, app_config, db)
        return job

    # ── 8. Finalizar ─────────────────────────────────────────────────────────
    _update_step(job, JobStep.SENDING_NOTIFICATION, db)
    final_status = (
        JobStatus.COMPLETED_WITH_WARNINGS if val_result.warnings else JobStatus.COMPLETED
    )
    job.status = final_status
    job.current_step = JobStep.DONE
    job.finished_at = utcnow()
    db.commit()

    _audit("pipeline_completed", "document_job", job.id, job.id,
           {"status": final_status, "simulate": effective_simulate})
    notification_service.notify(job, EventType.SUCCESS, app_config, db)

    logger.info("Pipeline completado job_id=%d status=%s", job_id, final_status)
    return job


# ---------------------------------------------------------------------------
# Acciones de reproceso
# ---------------------------------------------------------------------------

def reprocess_full(job_id: int, db: Session) -> DocumentJob:
    """Reprocesa el pipeline completo desde cero."""
    job = db.get(DocumentJob, job_id)
    if not job:
        raise ValueError(f"Job {job_id} no encontrado")
    # Limpiar resultados anteriores
    job.extracted_text = None
    job.llm_prompt = None
    job.llm_raw_response = None
    job.generated_json = None
    job.validation_errors_json = None
    job.warnings_json = None
    job.final_payload_json = None
    job.api_response_status = None
    job.api_response_body = None
    job.last_error = None
    job.is_duplicate = False
    job.duplicate_of_job_id = None
    db.commit()
    audit_service.log_event(db, "reprocess_full", "document_job", job_id, job_id)
    return run_pipeline(job_id, db)


def regenerate_json(job_id: int, db: Session) -> DocumentJob:
    """
    Re-llama al LLM usando el texto ya extraído.
    No reextrae el PDF.
    """
    job = db.get(DocumentJob, job_id)
    if not job:
        raise ValueError(f"Job {job_id} no encontrado")
    if not job.extracted_text:
        raise ValueError("No hay texto extraído. Usá reproceso completo.")

    app_config = get_app_config_dict(db)
    job.status = JobStatus.PROCESSING
    job.current_step = JobStep.CALLING_LLM
    db.commit()

    prompt, raw, parsed, error = llm_service.process(job.extracted_text, app_config)
    job.llm_prompt = prompt
    job.llm_raw_response = raw

    if error or parsed is None:
        _fail_job(job, JobStatus.PROCESSING_ERROR, f"LLM error: {error}", db)
        return job

    job.generated_json = json.dumps(parsed, ensure_ascii=False)

    output_schema = app_config.get("output_schema", {})
    val_result = validation_service.validate(parsed, output_schema)
    job.validation_errors_json = json.dumps(val_result.errors)
    job.warnings_json = json.dumps(val_result.warnings)

    if val_result.is_valid:
        final_payload = payload_service.build(parsed, app_config)
        job.final_payload_json = json.dumps(final_payload, ensure_ascii=False)
        job.status = JobStatus.COMPLETED_WITH_WARNINGS if val_result.warnings else JobStatus.COMPLETED
    else:
        job.status = JobStatus.VALIDATION_ERROR

    job.current_step = JobStep.DONE
    job.finished_at = utcnow()
    db.commit()
    audit_service.log_event(db, "regenerate_json", "document_job", job_id, job_id)
    return job


def resend_api(job_id: int, db: Session) -> DocumentJob:
    """
    Reenvía el payload ya generado a la API, sin re-llamar al LLM.
    """
    job = db.get(DocumentJob, job_id)
    if not job:
        raise ValueError(f"Job {job_id} no encontrado")
    if not job.final_payload_json and not job.generated_json:
        raise ValueError("No hay payload generado para reenviar.")

    app_config = get_app_config_dict(db)
    payload_str = job.final_payload_json or job.generated_json
    try:
        payload = json.loads(payload_str)
    except Exception:
        payload = payload_str

    job.status = JobStatus.PROCESSING
    job.current_step = JobStep.SENDING_API
    db.commit()

    delivery = api_delivery_service.send(payload, app_config, simulate=job.simulate)
    job.api_response_status = delivery.status_code
    job.api_response_body = delivery.body

    if delivery.success or job.simulate:
        job.status = JobStatus.COMPLETED
    else:
        job.status = JobStatus.DELIVERY_ERROR
        job.last_error = delivery.error

    job.current_step = JobStep.DONE
    job.finished_at = utcnow()
    db.commit()
    audit_service.log_event(db, "resend_api", "document_job", job_id, job_id)
    return job
