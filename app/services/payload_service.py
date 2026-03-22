"""
Construcción del payload REST final.
Soporta dos modos:
  - raw_extracted_json: usa el JSON generado por el LLM directamente.
  - templated_payload: usa una plantilla con placeholders {{field.path}}.
"""
import json
import logging
import re
from typing import Any

logger = logging.getLogger(__name__)


def _get_nested(data: dict, dotted_key: str) -> Any:
    """
    Accede a un valor anidado usando notación punteada.
    Ej: 'supplier.name' → data['supplier']['name']
    """
    parts = dotted_key.split(".")
    val = data
    for part in parts:
        if not isinstance(val, dict):
            return None
        val = val.get(part)
    return val


def _replace_placeholders(template: str, data: dict) -> str:
    """
    Reemplaza {{campo}} y {{campo.subcampo}} con valores del dict.
    Para arrays, los serializa a JSON.
    """
    def replacer(match: re.Match) -> str:
        key = match.group(1).strip()
        if key == "extracted_json":
            return json.dumps(data, ensure_ascii=False)
        val = _get_nested(data, key)
        if val is None:
            return "null"
        if isinstance(val, (dict, list)):
            return json.dumps(val, ensure_ascii=False)
        return str(val)

    return re.sub(r"\{\{([\w.]+)\}\}", replacer, template)


def build(generated_json: dict, app_config: dict) -> dict | str:
    """
    Construye el payload final según la configuración de api_config.
    Retorna el payload (dict o string según template).
    """
    api_cfg = app_config.get("api_config", {})
    mode = api_cfg.get("payload_mode", "raw_extracted_json")

    if mode == "raw_extracted_json":
        logger.debug("Payload mode: raw_extracted_json")
        return generated_json

    elif mode == "templated_payload":
        template = api_cfg.get("payload_template", "")
        if not template:
            logger.warning("payload_mode=templated_payload pero payload_template está vacío. Usando JSON raw.")
            return generated_json

        logger.debug("Payload mode: templated_payload")
        rendered = _replace_placeholders(template, generated_json)
        # Intentar parsear como JSON; si no, devolver como string
        try:
            return json.loads(rendered)
        except json.JSONDecodeError:
            return rendered

    else:
        logger.warning("payload_mode desconocido: '%s'. Usando raw_extracted_json.", mode)
        return generated_json
