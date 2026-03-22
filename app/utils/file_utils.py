"""
Utilidades para manejo de archivos: nombres seguros, paths, guardado.
"""
import os
import re
import uuid
from datetime import datetime
from pathlib import Path


def safe_filename(name: str) -> str:
    """
    Devuelve un nombre de archivo seguro: quita caracteres peligrosos,
    preserva la extensión, limita la longitud.
    """
    name = os.path.basename(name)
    name = re.sub(r"[^\w\.\-]", "_", name)
    name = re.sub(r"_+", "_", name).strip("_.")
    if len(name) > 200:
        stem, ext = os.path.splitext(name)
        name = stem[:196] + ext
    return name or "file"


def unique_filename(original: str) -> str:
    """
    Genera un nombre único basado en timestamp + UUID corto + nombre original seguro.
    Evita colisiones sin depender solo del nombre original.
    """
    stamp = datetime.utcnow().strftime("%Y%m%d_%H%M%S")
    uid = uuid.uuid4().hex[:8]
    safe = safe_filename(original)
    return f"{stamp}_{uid}_{safe}"


def ensure_dir(path: Path) -> Path:
    """Crea el directorio si no existe. Retorna el path."""
    path.mkdir(parents=True, exist_ok=True)
    return path


def save_upload(content: bytes, destination_dir: Path, original_name: str) -> Path:
    """
    Guarda bytes en destination_dir usando un nombre único.
    Retorna el path completo del archivo guardado.
    """
    ensure_dir(destination_dir)
    filename = unique_filename(original_name)
    dest = destination_dir / filename
    dest.write_bytes(content)
    return dest


def save_text(content: str, destination_dir: Path, filename: str) -> Path:
    """Guarda texto en un archivo dentro de destination_dir."""
    ensure_dir(destination_dir)
    dest = destination_dir / filename
    dest.write_text(content, encoding="utf-8")
    return dest


def is_pdf(content: bytes) -> bool:
    """Verifica que los primeros bytes correspondan a un PDF."""
    return content[:4] == b"%PDF"
