"""
Utilidades para manejo de JSON: parseo robusto, extracción desde texto LLM.
"""
import json
import re
from typing import Any


def try_parse_json(text: str) -> tuple[Any | None, str | None]:
    """
    Intenta parsear JSON. Si falla, intenta extraer un bloque JSON del texto.
    Retorna (parsed_object, error_message).
    """
    if not text or not text.strip():
        return None, "Texto vacío"

    # Intento directo
    try:
        return json.loads(text.strip()), None
    except json.JSONDecodeError:
        pass

    # Intento: extraer bloque JSON delimitado por ```json ... ``` o ``` ... ```
    match = re.search(r"```(?:json)?\s*(\{.*?\})\s*```", text, re.DOTALL)
    if match:
        try:
            return json.loads(match.group(1)), None
        except json.JSONDecodeError:
            pass

    # Intento: buscar el primer { ... } balanceado
    start = text.find("{")
    if start != -1:
        depth = 0
        for i, ch in enumerate(text[start:], start=start):
            if ch == "{":
                depth += 1
            elif ch == "}":
                depth -= 1
                if depth == 0:
                    candidate = text[start : i + 1]
                    try:
                        return json.loads(candidate), None
                    except json.JSONDecodeError:
                        break

    return None, "No se pudo extraer JSON válido de la respuesta"


def pretty_json(obj: Any) -> str:
    """Serializa un objeto a JSON formateado."""
    return json.dumps(obj, ensure_ascii=False, indent=2)


def safe_loads(text: str | None, default: Any = None) -> Any:
    """json.loads con fallback silencioso."""
    if not text:
        return default
    try:
        return json.loads(text)
    except Exception:
        return default
