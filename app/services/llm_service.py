"""
Integración con LLM (OpenAI) para extracción de datos estructurados desde texto.

Construye un prompt robusto usando el perfil de documento y el schema
de salida configurado. Pide explícitamente JSON puro sin markdown ni explicaciones.
"""
import json
import logging
from typing import Any

from app.config import settings
from app.utils.json_utils import try_parse_json

logger = logging.getLogger(__name__)


# ---------------------------------------------------------------------------
# Construcción del prompt
# ---------------------------------------------------------------------------

def _describe_schema(schema: dict, indent: int = 0) -> str:
    """
    Genera una descripción textual del schema para incluir en el prompt.
    Recursiva para objetos y arrays anidados.
    """
    lines: list[str] = []
    pad = "  " * indent

    if schema.get("type") == "object":
        for field in schema.get("fields", []):
            req = "(requerido)" if field.get("required") else "(opcional)"
            ftype = field.get("type", "string")
            desc = field.get("description", "")
            hint = field.get("llm_hint", "")
            example = field.get("example", "")

            line = f"{pad}- {field['key']} [{ftype}] {req}"
            if desc:
                line += f": {desc}"
            if hint:
                line += f". Hint: {hint}"
            if example != "":
                line += f". Ejemplo: {example}"
            lines.append(line)

            if ftype == "object" and "fields" in field:
                lines.append(_describe_schema(field, indent + 1))
            elif ftype == "array" and "items" in field:
                lines.append(f"{pad}  Cada elemento del array:")
                lines.append(_describe_schema(field["items"], indent + 2))

    return "\n".join(lines)


def build_prompt(extracted_text: str, app_config: dict) -> str:
    """
    Construye el prompt completo para el LLM.
    Usa document_profile y output_schema de la configuración funcional.
    """
    profile = app_config.get("document_profile", {})
    schema = app_config.get("output_schema", {})

    business_context = profile.get("business_context", "")
    instructions = profile.get("llm_general_instructions", "")
    doc_type = profile.get("document_type_name", "Documento")
    language = profile.get("expected_language", "es")

    schema_description = _describe_schema(schema)

    prompt = f"""Eres un asistente especializado en extracción de datos de documentos.

CONTEXTO DE NEGOCIO:
{business_context}

TIPO DE DOCUMENTO: {doc_type}
IDIOMA ESPERADO: {language}

INSTRUCCIONES GENERALES:
{instructions}

SCHEMA DE SALIDA:
Debes extraer exactamente los siguientes campos y devolver ÚNICAMENTE un objeto JSON válido.
No incluyas explicaciones, no uses markdown, no uses bloques de código (``` o similar).
Devuelve SOLO el JSON, nada más.

{schema_description}

REGLAS:
- Si no encontrás un dato, usá null (no inventes información).
- Los campos de tipo "date" deben estar en formato YYYY-MM-DD.
- Los campos numéricos deben ser números (no strings).
- Los campos booleanos deben ser true/false.
- Los arrays vacíos son válidos: [].
- Respetá exactamente los nombres de los campos del schema.

TEXTO DEL DOCUMENTO:
---
{extracted_text}
---

Responde ÚNICAMENTE con el JSON estructurado según el schema indicado. Sin texto adicional."""

    return prompt


# ---------------------------------------------------------------------------
# Llamada al LLM
# ---------------------------------------------------------------------------

def call_llm(prompt: str) -> tuple[str, dict | None, str | None]:
    """
    Llama a la API del LLM y retorna (raw_response, parsed_json, error).
    """
    api_key = settings.llm_api_key
    if not api_key or api_key.startswith("REPLACE"):
        return "", None, "API key de LLM no configurada"

    try:
        from openai import OpenAI
        client = OpenAI(api_key=api_key)

        logger.info("Llamando a OpenAI modelo=%s", settings.llm_model)
        response = client.chat.completions.create(
            model=settings.llm_model,
            messages=[
                {
                    "role": "system",
                    "content": (
                        "Eres un extractor de datos. "
                        "Siempre respondés con JSON puro, sin markdown, sin explicaciones."
                    ),
                },
                {"role": "user", "content": prompt},
            ],
            temperature=settings.llm_temperature,
            max_tokens=4096,
        )

        raw = response.choices[0].message.content or ""
        logger.info("Respuesta LLM: %d chars", len(raw))

        parsed, error = try_parse_json(raw)
        if error:
            logger.warning("No se pudo parsear JSON de respuesta LLM: %s", error)
        return raw, parsed, error

    except ImportError:
        return "", None, "Librería 'openai' no instalada. Ejecutá: pip install openai"
    except Exception as exc:
        logger.error("Error llamando LLM: %s", exc)
        return "", None, str(exc)


def process(extracted_text: str, app_config: dict) -> tuple[str, str, dict | None, str | None]:
    """
    Punto de entrada principal.
    Retorna (prompt, raw_response, parsed_json, error_message).
    """
    prompt = build_prompt(extracted_text, app_config)
    raw, parsed, error = call_llm(prompt)
    return prompt, raw, parsed, error
