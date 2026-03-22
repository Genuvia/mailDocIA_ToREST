"""
Utilidades para hashing de archivos.
"""
import hashlib
from pathlib import Path


def sha256_bytes(data: bytes) -> str:
    """SHA-256 de bytes en memoria. Retorna hex string."""
    return hashlib.sha256(data).hexdigest()


def sha256_file(path: Path) -> str:
    """SHA-256 de un archivo en disco. Lee en bloques para archivos grandes."""
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()
