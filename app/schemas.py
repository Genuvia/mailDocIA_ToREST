"""
Constantes de estado y modelos Pydantic para validación interna.
"""
from __future__ import annotations
from dataclasses import dataclass, field
from typing import Any


# ---------------------------------------------------------------------------
# Constantes de estado de los jobs
# ---------------------------------------------------------------------------

class JobStatus:
    PENDING = "pending"
    PROCESSING = "processing"
    COMPLETED = "completed"
    COMPLETED_WITH_WARNINGS = "completed_with_warnings"
    VALIDATION_ERROR = "validation_error"
    PROCESSING_ERROR = "processing_error"
    DELIVERY_ERROR = "delivery_error"
    DUPLICATE = "duplicate"
    CANCELLED = "cancelled"

    ALL = [
        PENDING, PROCESSING, COMPLETED, COMPLETED_WITH_WARNINGS,
        VALIDATION_ERROR, PROCESSING_ERROR, DELIVERY_ERROR, DUPLICATE, CANCELLED,
    ]

    LABELS = {
        PENDING: "Pendiente",
        PROCESSING: "Procesando",
        COMPLETED: "Completado",
        COMPLETED_WITH_WARNINGS: "Completado con advertencias",
        VALIDATION_ERROR: "Error de validación",
        PROCESSING_ERROR: "Error de procesamiento",
        DELIVERY_ERROR: "Error de envío",
        DUPLICATE: "Duplicado",
        CANCELLED: "Cancelado",
    }

    BADGE_CLASS = {
        PENDING: "secondary",
        PROCESSING: "primary",
        COMPLETED: "success",
        COMPLETED_WITH_WARNINGS: "warning",
        VALIDATION_ERROR: "warning",
        PROCESSING_ERROR: "danger",
        DELIVERY_ERROR: "danger",
        DUPLICATE: "info",
        CANCELLED: "dark",
    }


class JobStep:
    CREATED = "created"
    EXTRACTING_TEXT = "extracting_text"
    OCR = "ocr"
    CALLING_LLM = "calling_llm"
    VALIDATING_JSON = "validating_json"
    BUILDING_PAYLOAD = "building_payload"
    SENDING_API = "sending_api"
    SENDING_NOTIFICATION = "sending_notification"
    DONE = "done"

    LABELS = {
        CREATED: "Creado",
        EXTRACTING_TEXT: "Extrayendo texto",
        OCR: "OCR",
        CALLING_LLM: "Llamando LLM",
        VALIDATING_JSON: "Validando JSON",
        BUILDING_PAYLOAD: "Construyendo payload",
        SENDING_API: "Enviando a API",
        SENDING_NOTIFICATION: "Enviando notificación",
        DONE: "Terminado",
    }


class ExtractionMethod:
    DIRECT = "direct"
    OCR = "ocr"
    NONE = "none"


class SourceType:
    EMAIL = "email"
    MANUAL = "manual"


class EventType:
    SUCCESS = "success"
    VALIDATION_ERROR = "validation_error"
    PROCESSING_ERROR = "processing_error"
    DELIVERY_ERROR = "delivery_error"
    DUPLICATE = "duplicate"


# ---------------------------------------------------------------------------
# Resultado de validación de JSON
# ---------------------------------------------------------------------------

@dataclass
class ValidationResult:
    is_valid: bool
    errors: list[str] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)


# ---------------------------------------------------------------------------
# Resultado de envío a API
# ---------------------------------------------------------------------------

@dataclass
class ApiDeliveryResult:
    success: bool
    status_code: int | None
    body: str | None
    error: str | None = None


# ---------------------------------------------------------------------------
# Resultado de extracción de texto
# ---------------------------------------------------------------------------

@dataclass
class ExtractionResult:
    text: str
    method: str            # direct / ocr / none
    page_count: int = 0
    char_count: int = 0
    usable: bool = True


# ---------------------------------------------------------------------------
# Configuración funcional (estructura del JSON en mdr_app_config)
# ---------------------------------------------------------------------------

DEFAULT_APP_CONFIG: dict[str, Any] = {
    "mail_config": {
        "imap_host": "c2800164.ferozo.com",
        "imap_port": 993,
        "imap_username": "gastos@genuviait.com",
        "imap_password": "",
        "imap_use_ssl": True,
        "imap_folder": "INBOX",
        "mark_as_read_after_processing": True,
        "processed_folder_name": "Procesados",
        "error_folder_name": "Errores",
    },
    "smtp_config": {
        "smtp_host": "c2800164.ferozo.com",
        "smtp_port": 465,
        "smtp_username": "gastos@genuviait.com",
        "smtp_password": "",
        "smtp_use_ssl": True,
        "from_email": "gastos@genuviait.com",
    },
    "document_profile": {
        "document_type_name": "Factura",
        "description": "Factura comercial de proveedor",
        "business_context": (
            "Empresa: Genuvia SRL, CUIT: 30-71895275-8. "
            "Procesamos facturas de proveedores argentinos."
        ),
        "llm_general_instructions": (
            "Extraer los datos principales de la factura. "
            "Si no encontrás un dato, usar null. "
            "No inventes información. "
            "El número de factura argentino tiene formato PPPP-NNNNNNNN (ej: 0001-00001234)."
        ),
        "expected_language": "es",
        "allow_multiple_pdfs_per_email": True,
    },
    "output_schema": {
        "type": "object",
        "fields": [
            {
                "key": "invoice_number",
                "type": "string",
                "required": True,
                "description": "Número de factura",
                "example": "0001-00001234",
                "llm_hint": "Buscar número principal de factura con formato PPPP-NNNNNNNN",
            },
            {
                "key": "invoice_type",
                "type": "string",
                "required": True,
                "description": "Tipo de comprobante",
                "example": "FC-A",
                "llm_hint": "Tipo: FC-A, FC-B, FC-C, NC-A, NC-B, ND-A, ND-B, etc.",
            },
            {
                "key": "issue_date",
                "type": "date",
                "required": True,
                "description": "Fecha de emisión",
                "example": "2025-01-15",
            },
            {
                "key": "total_amount",
                "type": "number",
                "required": True,
                "description": "Importe total",
                "llm_hint": "Importe total del comprobante en pesos",
            },
            {
                "key": "net_amount",
                "type": "number",
                "required": False,
                "description": "Importe neto gravado",
            },
            {
                "key": "vat_amount",
                "type": "number",
                "required": False,
                "description": "IVA total",
            },
            {
                "key": "vat_rate",
                "type": "number",
                "required": False,
                "description": "Alícuota IVA",
                "example": 21,
            },
            {
                "key": "supplier",
                "type": "object",
                "required": True,
                "fields": [
                    {"key": "name", "type": "string", "required": True, "description": "Razón social"},
                    {"key": "cuit", "type": "string", "required": True, "description": "CUIT", "example": "20-12345678-9"},
                    {"key": "address", "type": "string", "required": False, "description": "Domicilio fiscal"},
                    {"key": "iva_condition", "type": "string", "required": False, "description": "Condición IVA", "example": "Responsable Inscripto"},
                ],
            },
            {
                "key": "line_items",
                "type": "array",
                "required": False,
                "items": {
                    "type": "object",
                    "fields": [
                        {"key": "description", "type": "string", "required": True},
                        {"key": "quantity", "type": "number", "required": False},
                        {"key": "unit_price", "type": "number", "required": False},
                        {"key": "amount", "type": "number", "required": False},
                    ],
                },
            },
        ],
    },
    "api_config": {
        "base_url": "https://api.ejemplo.com",
        "endpoint_path": "/facturas",
        "http_method": "POST",
        "timeout_seconds": 30,
        "retry_count": 2,
        "retry_delay_seconds": 5,
        "auth_type": "none",
        "auth_config": {},
        "headers": {"Content-Type": "application/json"},
        "query_params": {},
        "payload_mode": "raw_extracted_json",
        "payload_template": "",
        "success_status_codes": [200, 201],
    },
    "notification_config": {
        "enabled": False,
        "notify_on_success": True,
        "notify_on_validation_error": True,
        "notify_on_processing_error": True,
        "notify_on_delivery_error": True,
        "notify_on_duplicate": False,
        "to_emails": [],
        "cc_emails": [],
        "bcc_emails": [],
        "attach_original_pdf": False,
        "attach_generated_json": False,
        "include_api_response": True,
        "detail_level": "medium",
    },
    "general_options": {
        "duplicate_detection_enabled": True,
        "allow_manual_real_send": True,
        "default_manual_send_mode": "simulate",
        "keep_files_on_disk": True,
        "max_pdf_size_mb": 20,
    },
}
