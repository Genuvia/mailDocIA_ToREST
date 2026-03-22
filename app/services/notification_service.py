"""
Envío de notificaciones por mail según el resultado del procesamiento.
Usa SMTP configurable desde la configuración funcional global.
"""
import json
import logging
import smtplib
import ssl
from email.mime.base import MIMEBase
from email.mime.multipart import MIMEMultipart
from email.mime.text import MIMEText
from email import encoders
from pathlib import Path
from typing import Any

from sqlalchemy.orm import Session

from app.models import DocumentJob, NotificationLog
from app.schemas import EventType

logger = logging.getLogger(__name__)


def _should_notify(event_type: str, notif_cfg: dict) -> bool:
    """Determina si se debe enviar notificación para este tipo de evento."""
    if not notif_cfg.get("enabled", False):
        return False
    mapping = {
        EventType.SUCCESS: "notify_on_success",
        EventType.VALIDATION_ERROR: "notify_on_validation_error",
        EventType.PROCESSING_ERROR: "notify_on_processing_error",
        EventType.DELIVERY_ERROR: "notify_on_delivery_error",
        EventType.DUPLICATE: "notify_on_duplicate",
    }
    key = mapping.get(event_type)
    return bool(key and notif_cfg.get(key, False))


def _build_subject(event_type: str, job: DocumentJob) -> str:
    labels = {
        EventType.SUCCESS: "Procesado exitosamente",
        EventType.VALIDATION_ERROR: "Error de validación",
        EventType.PROCESSING_ERROR: "Error de procesamiento",
        EventType.DELIVERY_ERROR: "Error al enviar a API",
        EventType.DUPLICATE: "Documento duplicado detectado",
    }
    label = labels.get(event_type, event_type)
    filename = job.uploaded_file_name or f"job#{job.id}"
    return f"[PDF Mail Processor] {label}: {filename}"


def _build_body(event_type: str, job: DocumentJob, app_config: dict, detail_level: str) -> str:
    """Construye el cuerpo del email según el nivel de detalle."""
    lines = [
        f"Evento: {event_type}",
        f"Archivo: {job.uploaded_file_name or '-'}",
        f"Job ID: {job.id}",
        f"Origen: {job.source_type}",
        f"Estado: {job.status}",
        f"Paso actual: {job.current_step or '-'}",
    ]

    if job.last_error:
        lines.append(f"Error: {job.last_error}")

    if detail_level in ("medium", "full_debug"):
        if job.validation_errors_json:
            try:
                errs = json.loads(job.validation_errors_json)
                if errs:
                    lines.append("\nErrores de validación:")
                    for e in errs:
                        lines.append(f"  - {e}")
            except Exception:
                pass

    if detail_level == "full_debug":
        if job.generated_json:
            lines.append(f"\nJSON generado:\n{job.generated_json[:2000]}")
        if app_config.get("notification_config", {}).get("include_api_response") and job.api_response_body:
            lines.append(f"\nRespuesta API (HTTP {job.api_response_status}):\n{job.api_response_body[:1000]}")

    return "\n".join(lines)


def _send_smtp(
    smtp_cfg: dict,
    to_emails: list[str],
    cc_emails: list[str],
    bcc_emails: list[str],
    subject: str,
    body: str,
    attachments: list[tuple[str, bytes]] | None = None,
) -> tuple[bool, str | None]:
    """Envía el mail por SMTP. Retorna (success, error_message)."""
    host = smtp_cfg.get("smtp_host", "")
    port = int(smtp_cfg.get("smtp_port", 465))
    username = smtp_cfg.get("smtp_username", "")
    password = smtp_cfg.get("smtp_password", "")
    use_ssl = smtp_cfg.get("smtp_use_ssl", True)
    from_email = smtp_cfg.get("from_email", username)

    all_recipients = to_emails + cc_emails + bcc_emails
    if not all_recipients:
        return False, "No hay destinatarios configurados"
    if not host:
        return False, "smtp_host no configurado"

    try:
        msg = MIMEMultipart()
        msg["From"] = from_email
        msg["To"] = ", ".join(to_emails)
        if cc_emails:
            msg["Cc"] = ", ".join(cc_emails)
        msg["Subject"] = subject
        msg.attach(MIMEText(body, "plain", "utf-8"))

        if attachments:
            for filename, data in attachments:
                part = MIMEBase("application", "octet-stream")
                part.set_payload(data)
                encoders.encode_base64(part)
                part.add_header("Content-Disposition", f"attachment; filename={filename}")
                msg.attach(part)

        if use_ssl:
            ctx = ssl.create_default_context()
            with smtplib.SMTP_SSL(host, port, context=ctx, timeout=15) as server:
                server.login(username, password)
                server.sendmail(from_email, all_recipients, msg.as_string())
        else:
            with smtplib.SMTP(host, port, timeout=15) as server:
                server.starttls(context=ssl.create_default_context())
                server.login(username, password)
                server.sendmail(from_email, all_recipients, msg.as_string())

        return True, None

    except Exception as exc:
        return False, str(exc)


def notify(job: DocumentJob, event_type: str, app_config: dict, db: Session) -> None:
    """
    Envía notificación según el evento. Registra en mdr_notification_log.
    No lanza excepciones para no interrumpir el pipeline.
    """
    notif_cfg = app_config.get("notification_config", {})
    if not _should_notify(event_type, notif_cfg):
        return

    to_emails = notif_cfg.get("to_emails", [])
    cc_emails = notif_cfg.get("cc_emails", [])
    bcc_emails = notif_cfg.get("bcc_emails", [])
    detail_level = notif_cfg.get("detail_level", "medium")

    subject = _build_subject(event_type, job)
    body = _build_body(event_type, job, app_config, detail_level)

    smtp_cfg = app_config.get("smtp_config", {})

    # Preparar adjuntos opcionales
    attachments: list[tuple[str, bytes]] = []
    if notif_cfg.get("attach_original_pdf") and job.uploaded_storage_path:
        pdf_path = Path(job.uploaded_storage_path)
        if pdf_path.exists():
            attachments.append((pdf_path.name, pdf_path.read_bytes()))

    if notif_cfg.get("attach_generated_json") and job.generated_json:
        json_filename = f"job_{job.id}_extracted.json"
        attachments.append((json_filename, job.generated_json.encode("utf-8")))

    success, error = _send_smtp(smtp_cfg, to_emails, cc_emails, bcc_emails, subject, body, attachments)

    # Registrar en notification_log
    try:
        log = NotificationLog(
            document_job_id=job.id,
            event_type=event_type,
            recipients=json.dumps(to_emails + cc_emails),
            subject=subject,
            body=body[:5000],
            success=success,
            error_message=error,
        )
        db.add(log)
        db.commit()
    except Exception as exc:
        logger.error("Error guardando notification_log: %s", exc)

    if success:
        logger.info("Notificación enviada [%s] a %s", event_type, to_emails)
    else:
        logger.warning("Error enviando notificación [%s]: %s", event_type, error)
