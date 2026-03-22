"""
Envío del payload a la API REST configurada.
Soporta: none, basic, bearer, api_key_header, api_key_query.
Maneja reintentos y guarda request/response.
"""
import json
import logging
import time
from typing import Any

import requests
from requests.auth import HTTPBasicAuth

from app.schemas import ApiDeliveryResult

logger = logging.getLogger(__name__)


def _build_headers(api_cfg: dict) -> dict:
    """Construye los headers HTTP según configuración."""
    headers = dict(api_cfg.get("headers", {}))
    auth_type = api_cfg.get("auth_type", "none")
    auth_config = api_cfg.get("auth_config", {})

    if auth_type == "bearer":
        token = auth_config.get("token", "")
        headers["Authorization"] = f"Bearer {token}"
    elif auth_type == "api_key_header":
        header_name = auth_config.get("header_name", "X-API-Key")
        headers[header_name] = auth_config.get("api_key", "")

    return headers


def _build_query_params(api_cfg: dict) -> dict:
    """Construye los query params incluyendo api_key_query si aplica."""
    params = dict(api_cfg.get("query_params", {}))
    auth_type = api_cfg.get("auth_type", "none")
    auth_config = api_cfg.get("auth_config", {})

    if auth_type == "api_key_query":
        param_name = auth_config.get("param_name", "api_key")
        params[param_name] = auth_config.get("api_key", "")

    return params


def _get_basic_auth(api_cfg: dict) -> HTTPBasicAuth | None:
    if api_cfg.get("auth_type") == "basic":
        auth_config = api_cfg.get("auth_config", {})
        return HTTPBasicAuth(auth_config.get("username", ""), auth_config.get("password", ""))
    return None


def send(payload: Any, app_config: dict, simulate: bool = False) -> ApiDeliveryResult:
    """
    Envía el payload a la API REST.
    Si simulate=True, no envía pero registra lo que enviaría.
    """
    api_cfg = app_config.get("api_config", {})
    base_url = api_cfg.get("base_url", "").rstrip("/")
    endpoint = api_cfg.get("endpoint_path", "").lstrip("/")
    url = f"{base_url}/{endpoint}" if endpoint else base_url
    method = api_cfg.get("http_method", "POST").upper()
    timeout = int(api_cfg.get("timeout_seconds", 30))
    retry_count = int(api_cfg.get("retry_count", 2))
    retry_delay = int(api_cfg.get("retry_delay_seconds", 5))
    success_codes = api_cfg.get("success_status_codes", [200, 201])

    if simulate:
        logger.info("SIMULACIÓN: POST %s | payload=%s chars", url, len(json.dumps(payload)))
        return ApiDeliveryResult(
            success=True,
            status_code=None,
            body="[SIMULADO - no se envió a la API]",
        )

    if not base_url:
        return ApiDeliveryResult(success=False, status_code=None, body=None, error="URL de API no configurada")

    headers = _build_headers(api_cfg)
    params = _build_query_params(api_cfg)
    auth = _get_basic_auth(api_cfg)

    last_error: str | None = None
    last_status: int | None = None
    last_body: str | None = None

    for attempt in range(retry_count + 1):
        try:
            logger.info("Enviando a API: %s %s (intento %d)", method, url, attempt + 1)
            resp = requests.request(
                method=method,
                url=url,
                json=payload if isinstance(payload, (dict, list)) else None,
                data=payload if isinstance(payload, str) else None,
                headers=headers,
                params=params,
                auth=auth,
                timeout=timeout,
            )
            last_status = resp.status_code
            last_body = resp.text[:10000]  # limitar tamaño guardado

            if resp.status_code in success_codes:
                logger.info("API respondió %d (OK)", resp.status_code)
                return ApiDeliveryResult(success=True, status_code=last_status, body=last_body)
            else:
                last_error = f"HTTP {resp.status_code}"
                logger.warning("API respondió %d (error)", resp.status_code)

        except requests.exceptions.Timeout:
            last_error = "Timeout al conectar con la API"
            logger.warning("Timeout en intento %d", attempt + 1)
        except requests.exceptions.ConnectionError as exc:
            last_error = f"Error de conexión: {exc}"
            logger.warning("Error de conexión en intento %d: %s", attempt + 1, exc)
        except Exception as exc:
            last_error = str(exc)
            logger.error("Error inesperado enviando a API: %s", exc)

        if attempt < retry_count:
            logger.info("Esperando %ds antes de reintentar...", retry_delay)
            time.sleep(retry_delay)

    return ApiDeliveryResult(
        success=False,
        status_code=last_status,
        body=last_body,
        error=last_error,
    )
