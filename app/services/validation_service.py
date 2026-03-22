"""
Validación de JSON generado contra el schema declarativo.
Soporta: string, number, integer, boolean, date, object, array.
Retorna lista de errores y warnings.
"""
import logging
import re
from typing import Any

from app.schemas import ValidationResult

logger = logging.getLogger(__name__)

DATE_PATTERN = re.compile(r"^\d{4}-\d{2}-\d{2}$")


def _validate_value(
    value: Any,
    field_def: dict,
    path: str,
    errors: list[str],
    warnings: list[str],
) -> None:
    """Valida un valor individual contra su definición de campo."""
    ftype = field_def.get("type", "string")
    required = field_def.get("required", False)

    if value is None:
        if required:
            errors.append(f"Campo requerido faltante: {path}")
        return

    if ftype == "string":
        if not isinstance(value, str):
            errors.append(f"Tipo incorrecto en {path}: esperado string, got {type(value).__name__}")

    elif ftype in ("number", "float"):
        if not isinstance(value, (int, float)):
            errors.append(f"Tipo incorrecto en {path}: esperado number, got {type(value).__name__}")

    elif ftype == "integer":
        if not isinstance(value, int) or isinstance(value, bool):
            errors.append(f"Tipo incorrecto en {path}: esperado integer, got {type(value).__name__}")

    elif ftype == "boolean":
        if not isinstance(value, bool):
            errors.append(f"Tipo incorrecto en {path}: esperado boolean, got {type(value).__name__}")

    elif ftype == "date":
        if not isinstance(value, str):
            errors.append(f"Tipo incorrecto en {path}: fecha debe ser string YYYY-MM-DD")
        elif not DATE_PATTERN.match(value):
            errors.append(f"Formato de fecha inválido en {path}: '{value}' (esperado YYYY-MM-DD)")

    elif ftype == "object":
        if not isinstance(value, dict):
            errors.append(f"Tipo incorrecto en {path}: esperado object, got {type(value).__name__}")
        else:
            _validate_object(value, field_def, path, errors, warnings)

    elif ftype == "array":
        if not isinstance(value, list):
            errors.append(f"Tipo incorrecto en {path}: esperado array, got {type(value).__name__}")
        else:
            _validate_array(value, field_def, path, errors, warnings)

    # Validaciones opcionales
    if "enum" in field_def and value not in field_def["enum"]:
        warnings.append(f"Valor inesperado en {path}: '{value}' no está en {field_def['enum']}")

    if ftype in ("string",) and isinstance(value, str):
        if "regex" in field_def and not re.match(field_def["regex"], value):
            errors.append(f"Valor en {path} no cumple formato: '{field_def['regex']}'")
        if "min_length" in field_def and len(value) < field_def["min_length"]:
            warnings.append(f"Valor muy corto en {path}: {len(value)} < {field_def['min_length']}")

    if ftype in ("number", "integer") and isinstance(value, (int, float)):
        if "min" in field_def and value < field_def["min"]:
            warnings.append(f"Valor por debajo del mínimo en {path}: {value} < {field_def['min']}")
        if "max" in field_def and value > field_def["max"]:
            warnings.append(f"Valor por encima del máximo en {path}: {value} > {field_def['max']}")


def _validate_object(
    obj: dict,
    schema: dict,
    path: str,
    errors: list[str],
    warnings: list[str],
) -> None:
    """Valida un objeto contra los fields del schema."""
    for field_def in schema.get("fields", []):
        key = field_def["key"]
        child_path = f"{path}.{key}" if path else key
        value = obj.get(key)
        _validate_value(value, field_def, child_path, errors, warnings)


def _validate_array(
    arr: list,
    field_def: dict,
    path: str,
    errors: list[str],
    warnings: list[str],
) -> None:
    """Valida cada elemento del array contra el schema de items."""
    items_schema = field_def.get("items")
    if not items_schema:
        return
    if not arr:
        # Array vacío es válido (si llegamos aquí es porque el campo era opcional o la lista está vacía)
        return
    for i, item in enumerate(arr):
        item_path = f"{path}[{i}]"
        _validate_value(item, items_schema, item_path, errors, warnings)


def validate(data: dict | None, output_schema: dict) -> ValidationResult:
    """
    Valida el JSON generado por el LLM contra el schema declarativo.
    Retorna ValidationResult con is_valid, errors y warnings.
    """
    if data is None:
        return ValidationResult(is_valid=False, errors=["El JSON generado es None"])

    if not isinstance(data, dict):
        return ValidationResult(
            is_valid=False,
            errors=[f"Se esperaba un objeto JSON, se recibió {type(data).__name__}"],
        )

    errors: list[str] = []
    warnings: list[str] = []

    _validate_object(data, output_schema, "", errors, warnings)

    is_valid = len(errors) == 0
    if not is_valid:
        logger.warning("Validación fallida: %d errores", len(errors))
    elif warnings:
        logger.info("Validación ok con %d warnings", len(warnings))

    return ValidationResult(is_valid=is_valid, errors=errors, warnings=warnings)
