"""
Servicio OCR usando PaddleOCR.

REQUISITOS DE INSTALACIÓN (ver README):
  pip install paddlepaddle          # CPU wheel
  pip install paddleocr

Si PaddleOCR no está instalado, este servicio retorna error claro
sin romper el resto de la aplicación.

El PDF se convierte a imágenes usando PyMuPDF (sin necesitar poppler),
y cada imagen se pasa a PaddleOCR como array numpy.
"""
import logging
from pathlib import Path

import numpy as np
import fitz  # PyMuPDF

from app.schemas import ExtractionResult

logger = logging.getLogger(__name__)

# Intentar importar PaddleOCR de forma opcional
try:
    from paddleocr import PaddleOCR
    _ocr_engine: "PaddleOCR | None" = None
    PADDLEOCR_AVAILABLE = True
except ImportError:
    PADDLEOCR_AVAILABLE = False
    logger.warning(
        "PaddleOCR no está instalado. "
        "Para habilitar OCR: pip install paddlepaddle paddleocr"
    )


def _get_engine() -> "PaddleOCR":
    """Retorna la instancia singleton de PaddleOCR (se inicializa lazy)."""
    global _ocr_engine
    if _ocr_engine is None:
        logger.info("Inicializando PaddleOCR (primera vez, puede demorar)...")
        _ocr_engine = PaddleOCR(use_angle_cls=True, lang="es", show_log=False)
    return _ocr_engine


def _pdf_page_to_numpy(page: "fitz.Page", zoom: float = 2.0) -> np.ndarray:
    """
    Renderiza una página PDF a array numpy RGB usando PyMuPDF.
    zoom=2.0 → 144 DPI, suficiente para OCR de buena calidad.
    """
    mat = fitz.Matrix(zoom, zoom)
    pix = page.get_pixmap(matrix=mat, colorspace=fitz.csRGB)
    img = np.frombuffer(pix.samples, dtype=np.uint8).reshape(pix.height, pix.width, 3)
    return img


def extract_text(pdf_path: str | Path) -> ExtractionResult:
    """
    Extrae texto de un PDF usando OCR con PaddleOCR.
    Retorna ExtractionResult.
    """
    if not PADDLEOCR_AVAILABLE:
        return ExtractionResult(
            text="",
            method="none",
            usable=False,
        )

    pdf_path = Path(pdf_path)
    logger.info("Iniciando OCR en %s", pdf_path.name)

    try:
        engine = _get_engine()
        doc = fitz.open(str(pdf_path))
        all_lines: list[str] = []

        for page_num, page in enumerate(doc):
            logger.debug("OCR página %d/%d", page_num + 1, doc.page_count)
            img_array = _pdf_page_to_numpy(page)

            result = engine.ocr(img_array, cls=True)
            if result and result[0]:
                for line in result[0]:
                    # Cada línea es [[box], [text, confidence]]
                    if line and len(line) >= 2:
                        text_info = line[1]
                        if text_info and len(text_info) >= 1:
                            all_lines.append(str(text_info[0]))

        doc.close()

        full_text = "\n".join(all_lines).strip()
        char_count = len(full_text)
        usable = char_count > 50

        logger.info("OCR completado: %d líneas, %d chars | %s", len(all_lines), char_count, pdf_path.name)
        return ExtractionResult(
            text=full_text,
            method="ocr",
            page_count=doc.page_count,
            char_count=char_count,
            usable=usable,
        )

    except Exception as exc:
        logger.error("Error en OCR de %s: %s", pdf_path, exc)
        return ExtractionResult(text="", method="none", usable=False)
