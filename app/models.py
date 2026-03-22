"""
Modelos ORM SQLAlchemy.
Todas las tablas usan el prefijo 'mdr_' para convivir con las demás
tablas de la BD synvia sin conflictos.
"""
from datetime import datetime

from sqlalchemy import (
    BigInteger, Boolean, DateTime, ForeignKey,
    Integer, String, Text, UniqueConstraint,
)
from sqlalchemy.dialects.mysql import LONGTEXT
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db import Base


class AppConfig(Base):
    """Configuración funcional global del sistema (una sola fila)."""
    __tablename__ = "mdr_app_config"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    config_json: Mapped[str] = mapped_column(LONGTEXT, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime, default=datetime.utcnow, onupdate=datetime.utcnow
    )


class IncomingEmail(Base):
    """Registro de cada mail procesado desde IMAP."""
    __tablename__ = "mdr_incoming_email"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    message_id: Mapped[str | None] = mapped_column(String(512), nullable=True, unique=True)
    from_email: Mapped[str | None] = mapped_column(String(512), nullable=True)
    to_email: Mapped[str | None] = mapped_column(String(512), nullable=True)
    subject: Mapped[str | None] = mapped_column(String(1024), nullable=True)
    received_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    status: Mapped[str] = mapped_column(
        String(50), nullable=False, default="pending"
    )  # pending / processed / error / no_attachments
    raw_metadata_json: Mapped[str | None] = mapped_column(Text, nullable=True)
    processing_error: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)

    attachments: Mapped[list["EmailAttachment"]] = relationship(
        "EmailAttachment", back_populates="email", cascade="all, delete-orphan"
    )


class EmailAttachment(Base):
    """Adjunto PDF extraído de un mail."""
    __tablename__ = "mdr_email_attachment"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    incoming_email_id: Mapped[int | None] = mapped_column(
        Integer, ForeignKey("mdr_incoming_email.id"), nullable=True
    )
    file_name: Mapped[str] = mapped_column(String(512), nullable=False)
    mime_type: Mapped[str | None] = mapped_column(String(128), nullable=True)
    file_size: Mapped[int | None] = mapped_column(BigInteger, nullable=True)
    sha256_hash: Mapped[str | None] = mapped_column(String(64), nullable=True)
    storage_path: Mapped[str | None] = mapped_column(String(1024), nullable=True)
    status: Mapped[str] = mapped_column(String(50), nullable=False, default="saved")
    is_duplicate: Mapped[bool] = mapped_column(Boolean, default=False)
    duplicate_of_attachment_id: Mapped[int | None] = mapped_column(
        Integer, ForeignKey("mdr_email_attachment.id"), nullable=True
    )
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)

    email: Mapped["IncomingEmail | None"] = relationship(
        "IncomingEmail", back_populates="attachments"
    )
    job: Mapped["DocumentJob | None"] = relationship(
        "DocumentJob", back_populates="attachment", uselist=False
    )


class DocumentJob(Base):
    """
    Trabajo de procesamiento de un PDF.
    Rastrea cada paso del pipeline: extracción → LLM → validación → envío API.
    """
    __tablename__ = "mdr_document_job"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    source_type: Mapped[str] = mapped_column(
        String(20), nullable=False, default="manual"
    )  # email / manual
    incoming_email_id: Mapped[int | None] = mapped_column(
        Integer, ForeignKey("mdr_incoming_email.id"), nullable=True
    )
    email_attachment_id: Mapped[int | None] = mapped_column(
        Integer, ForeignKey("mdr_email_attachment.id"), nullable=True
    )
    uploaded_file_name: Mapped[str | None] = mapped_column(String(512), nullable=True)
    uploaded_storage_path: Mapped[str | None] = mapped_column(String(1024), nullable=True)
    sha256_hash: Mapped[str | None] = mapped_column(String(64), nullable=True)
    is_duplicate: Mapped[bool] = mapped_column(Boolean, default=False)
    duplicate_of_job_id: Mapped[int | None] = mapped_column(
        Integer, ForeignKey("mdr_document_job.id"), nullable=True
    )

    # Estado del pipeline
    status: Mapped[str] = mapped_column(
        String(50), nullable=False, default="pending"
    )
    # pending / processing / completed / completed_with_warnings /
    # validation_error / processing_error / delivery_error / duplicate / cancelled
    current_step: Mapped[str | None] = mapped_column(String(50), nullable=True)
    # created / extracting_text / ocr / calling_llm / validating_json /
    # building_payload / sending_api / sending_notification / done

    # Resultados de extracción
    text_extraction_method: Mapped[str | None] = mapped_column(
        String(20), nullable=True
    )  # direct / ocr / none
    extracted_text: Mapped[str | None] = mapped_column(LONGTEXT, nullable=True)

    # LLM
    llm_prompt: Mapped[str | None] = mapped_column(LONGTEXT, nullable=True)
    llm_raw_response: Mapped[str | None] = mapped_column(LONGTEXT, nullable=True)
    generated_json: Mapped[str | None] = mapped_column(LONGTEXT, nullable=True)

    # Validación
    validation_errors_json: Mapped[str | None] = mapped_column(Text, nullable=True)
    warnings_json: Mapped[str | None] = mapped_column(Text, nullable=True)

    # Payload y respuesta API
    final_payload_json: Mapped[str | None] = mapped_column(LONGTEXT, nullable=True)
    api_response_status: Mapped[int | None] = mapped_column(Integer, nullable=True)
    api_response_body: Mapped[str | None] = mapped_column(LONGTEXT, nullable=True)

    # Control
    attempts_count: Mapped[int] = mapped_column(Integer, default=0)
    last_error: Mapped[str | None] = mapped_column(Text, nullable=True)
    simulate: Mapped[bool] = mapped_column(Boolean, default=False)

    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)
    started_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    finished_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)

    attachment: Mapped["EmailAttachment | None"] = relationship(
        "EmailAttachment", back_populates="job"
    )
    notifications: Mapped[list["NotificationLog"]] = relationship(
        "NotificationLog", back_populates="job"
    )
    audit_logs: Mapped[list["AuditLog"]] = relationship(
        "AuditLog", back_populates="job"
    )


class NotificationLog(Base):
    """Registro de notificaciones enviadas por mail."""
    __tablename__ = "mdr_notification_log"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    document_job_id: Mapped[int | None] = mapped_column(
        Integer, ForeignKey("mdr_document_job.id"), nullable=True
    )
    event_type: Mapped[str] = mapped_column(String(50), nullable=False)
    recipients: Mapped[str | None] = mapped_column(Text, nullable=True)
    subject: Mapped[str | None] = mapped_column(String(1024), nullable=True)
    body: Mapped[str | None] = mapped_column(LONGTEXT, nullable=True)
    success: Mapped[bool] = mapped_column(Boolean, default=False)
    error_message: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)

    job: Mapped["DocumentJob | None"] = relationship(
        "DocumentJob", back_populates="notifications"
    )


class AuditLog(Base):
    """Auditoría de eventos importantes del sistema."""
    __tablename__ = "mdr_audit_log"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    entity_type: Mapped[str | None] = mapped_column(String(50), nullable=True)
    entity_id: Mapped[int | None] = mapped_column(Integer, nullable=True)
    document_job_id: Mapped[int | None] = mapped_column(
        Integer, ForeignKey("mdr_document_job.id"), nullable=True
    )
    action: Mapped[str] = mapped_column(String(100), nullable=False)
    detail_json: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)

    job: Mapped["DocumentJob | None"] = relationship(
        "DocumentJob", back_populates="audit_logs"
    )
