"""
Extracción de texto de PDFs usando PyMuPDF.
"""
import logging
import re
from pathlib import Path

import fitz  # PyMuPDF

from app.schemas import ExtractionResult

logger = logging.getLogger(__name__)

# Mínimo de caracteres legibles para considerar el texto "usable"
MIN_USABLE_CHARS = 100
# Proporción mínima de caracteres alfanuméricos (vs basura OCR/encoding)
MIN_READABLE_RATIO = 0.5


def extract_text(pdf_path: str | Path) -> ExtractionResult:
    """
    Extrae texto directo del PDF con PyMuPDF.
    Retorna ExtractionResult con el texto y metadata básica.
    """
    pdf_path = Path(pdf_path)
    logger.info("Extrayendo texto de %s", pdf_path.name)

    try:
        doc = fitz.open(str(pdf_path))
        pages_text = []
        for page in doc:
            pages_text.append(page.get_text("text"))
        doc.close()

        full_text = "\n\n".join(pages_text).strip()
        char_count = len(full_text)
        usable = is_text_usable(full_text)
        method = "direct" if usable else "none"

        logger.info(
            "Texto extraído: %d chars, usable=%s | %s",
            char_count, usable, pdf_path.name
        )
        return ExtractionResult(
            text=full_text,
            method=method,
            page_count=len(pages_text),
            char_count=char_count,
            usable=usable,
        )
    except Exception as exc:
        logger.error("Error extrayendo texto de %s: %s", pdf_path, exc)
        return ExtractionResult(text="", method="none", usable=False)


def is_text_usable(text: str) -> bool:
    """
    Determina si el texto extraído es suficientemente legible.
    Criterios:
    - No vacío
    - Al menos MIN_USABLE_CHARS caracteres
    - Proporción de chars alfanuméricos/espacios sobre total > MIN_READABLE_RATIO
    """
    if not text or len(text) < MIN_USABLE_CHARS:
        return False

    readable = sum(1 for c in text if c.isalnum() or c.isspace() or c in ".,;:$%/-")
    ratio = readable / max(len(text), 1)
    return ratio >= MIN_READABLE_RATIO


def get_page_count(pdf_path: str | Path) -> int:
    """Retorna el número de páginas del PDF."""
    try:
        doc = fitz.open(str(pdf_path))
        count = doc.page_count
        doc.close()
        return count
    except Exception:
        return 0
