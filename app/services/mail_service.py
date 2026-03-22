"""
Servicio de lectura de mails IMAP.
Lee mails nuevos, extrae adjuntos PDF, crea registros en BD.
"""
import email
import email.message
import imaplib
import json
import logging
from datetime import datetime
from email.header import decode_header
from pathlib import Path
from typing import Any

from sqlalchemy.orm import Session

from app.config import settings
from app.models import EmailAttachment, IncomingEmail
from app.utils.file_utils import ensure_dir, safe_filename, unique_filename
from app.utils.hash_utils import sha256_bytes

logger = logging.getLogger(__name__)


def _decode_header_str(header: str | None) -> str:
    """Decodifica headers de mail (pueden estar en base64 o quoted-printable)."""
    if not header:
        return ""
    parts = []
    for chunk, charset in decode_header(header):
        if isinstance(chunk, bytes):
            parts.append(chunk.decode(charset or "utf-8", errors="replace"))
        else:
            parts.append(chunk)
    return "".join(parts)


def _connect_imap(mail_cfg: dict) -> imaplib.IMAP4 | imaplib.IMAP4_SSL:
    """Conecta al servidor IMAP y retorna la conexión autenticada."""
    host = mail_cfg.get("imap_host", "")
    port = int(mail_cfg.get("imap_port", 993))
    username = mail_cfg.get("imap_username", "")
    password = mail_cfg.get("imap_password", "")
    use_ssl = mail_cfg.get("imap_use_ssl", True)

    if not host or not username or not password:
        raise ValueError("Configuración IMAP incompleta (host, username o password faltantes)")

    if use_ssl:
        conn = imaplib.IMAP4_SSL(host, port)
    else:
        conn = imaplib.IMAP4(host, port)

    conn.login(username, password)
    logger.info("Conectado a IMAP %s como %s", host, username)
    return conn


def _extract_pdf_attachments(
    msg: email.message.Message,
) -> list[tuple[str, bytes, str]]:
    """
    Extrae adjuntos PDF del mensaje.
    Retorna lista de (filename, content_bytes, mime_type).
    """
    pdfs = []
    for part in msg.walk():
        content_type = part.get_content_type()
        disposition = str(part.get("Content-Disposition", ""))

        is_attachment = "attachment" in disposition or "inline" in disposition
        is_pdf_mime = content_type in ("application/pdf", "application/octet-stream")
        filename = _decode_header_str(part.get_filename() or "")
        is_pdf_ext = filename.lower().endswith(".pdf")

        if (is_pdf_mime or is_pdf_ext) and is_attachment:
            data = part.get_payload(decode=True)
            if data and data[:4] == b"%PDF":
                pdfs.append((filename or "attachment.pdf", data, content_type))

    return pdfs


def poll_inbox(app_config: dict, db: Session) -> dict[str, int]:
    """
    Conecta al IMAP, lee mails no leídos, guarda metadata y adjuntos PDF.
    Retorna estadísticas: {mails_found, pdfs_saved, duplicates, errors}.
    """
    mail_cfg = app_config.get("mail_config", {})
    folder = mail_cfg.get("imap_folder", "INBOX")
    mark_read = mail_cfg.get("mark_as_read_after_processing", True)

    stats = {"mails_found": 0, "pdfs_saved": 0, "duplicates": 0, "errors": 0, "jobs_created": 0}

    try:
        conn = _connect_imap(mail_cfg)
    except Exception as exc:
        logger.error("No se pudo conectar al IMAP: %s", exc)
        return {**stats, "error_message": str(exc)}

    try:
        conn.select(f'"{folder}"')
        _, data = conn.search(None, "UNSEEN")
        mail_ids = data[0].split() if data and data[0] else []

        logger.info("Mails no leídos en %s: %d", folder, len(mail_ids))
        stats["mails_found"] = len(mail_ids)

        for uid in mail_ids:
            try:
                _, raw = conn.fetch(uid, "(RFC822)")
                raw_email = raw[0][1] if raw and raw[0] else None
                if not raw_email:
                    continue

                msg = email.message_from_bytes(raw_email)

                message_id = msg.get("Message-ID", "").strip()
                from_email = _decode_header_str(msg.get("From", ""))
                to_email = _decode_header_str(msg.get("To", ""))
                subject = _decode_header_str(msg.get("Subject", ""))

                # Parsear fecha
                date_str = msg.get("Date", "")
                try:
                    from email.utils import parsedate_to_datetime
                    received_at = parsedate_to_datetime(date_str)
                except Exception:
                    received_at = datetime.utcnow()

                # Evitar procesar mails duplicados por Message-ID
                if message_id:
                    existing = db.query(IncomingEmail).filter_by(message_id=message_id).first()
                    if existing:
                        logger.debug("Mail ya procesado: %s", message_id)
                        stats["duplicates"] += 1
                        continue

                # Guardar registro del mail
                incoming = IncomingEmail(
                    message_id=message_id or None,
                    from_email=from_email[:512],
                    to_email=to_email[:512],
                    subject=subject[:1024],
                    received_at=received_at,
                    status="pending",
                    raw_metadata_json=json.dumps({"headers": dict(msg.items())}),
                )
                db.add(incoming)
                db.flush()

                # Extraer PDFs
                pdfs = _extract_pdf_attachments(msg)
                if not pdfs:
                    incoming.status = "no_attachments"
                    db.commit()
                    continue

                attachments_saved = []
                for fname, data_bytes, mime_type in pdfs:
                    safe_name = unique_filename(fname)
                    dest_dir = ensure_dir(settings.attachments_path)
                    dest = dest_dir / safe_name
                    dest.write_bytes(data_bytes)

                    sha256 = sha256_bytes(data_bytes)

                    att = EmailAttachment(
                        incoming_email_id=incoming.id,
                        file_name=safe_filename(fname),
                        mime_type=mime_type,
                        file_size=len(data_bytes),
                        sha256_hash=sha256,
                        storage_path=str(dest),
                        status="saved",
                    )
                    db.add(att)
                    db.flush()
                    attachments_saved.append(att)
                    stats["pdfs_saved"] += 1

                incoming.status = "processed"
                db.commit()

                # Crear y ejecutar pipeline por cada adjunto
                from app.services.job_service import create_job_from_attachment, run_pipeline
                for att in attachments_saved:
                    job = create_job_from_attachment(att, incoming, db)
                    run_pipeline(job.id, db)
                    stats["jobs_created"] += 1

                # Marcar como leído
                if mark_read:
                    conn.store(uid, "+FLAGS", "\\Seen")

            except Exception as exc:
                logger.error("Error procesando mail UID %s: %s", uid, exc)
                stats["errors"] += 1
                db.rollback()

    finally:
        try:
            conn.logout()
        except Exception:
            pass

    logger.info("Poll completado: %s", stats)
    return stats
