"""
Carga y expone la configuración técnica desde config.ini.
Falla rápido si faltan valores críticos.
"""
import configparser
import os
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent


class Settings:
    def __init__(self):
        self._config = configparser.ConfigParser()
        config_path = BASE_DIR / "config.ini"
        if not config_path.exists():
            raise FileNotFoundError(
                f"No se encontró config.ini en {config_path}. "
                "Ejecutá init_db.py para configurar el sistema."
            )
        self._config.read(config_path, encoding="utf-8")
        self._validate()

    def _get(self, section: str, key: str, fallback=None) -> str:
        return self._config.get(section, key, fallback=fallback)

    def _validate(self):
        """Verifica que los valores críticos estén configurados."""
        required = [
            ("security", "password_hash"),
            ("security", "session_secret"),
            ("database", "host"),
            ("database", "database"),
            ("database", "user"),
            ("database", "password"),
        ]
        for section, key in required:
            val = self._get(section, key, fallback="")
            if not val or val.startswith("REPLACE"):
                raise ValueError(
                    f"config.ini: [{section}] {key} no está configurado. "
                    "Ejecutá init_db.py para inicializar."
                )

    # --- App ---
    @property
    def app_name(self) -> str:
        return self._get("app", "name", fallback="PDF Mail Processor")

    @property
    def app_host(self) -> str:
        return self._get("app", "host", fallback="127.0.0.1")

    @property
    def app_port(self) -> int:
        return int(self._get("app", "port", fallback="8000"))

    @property
    def debug(self) -> bool:
        return self._get("app", "debug", fallback="false").lower() == "true"

    # --- Seguridad ---
    @property
    def password_hash(self) -> str:
        return self._get("security", "password_hash")

    @property
    def session_secret(self) -> str:
        return self._get("security", "session_secret")

    # --- Base de datos ---
    @property
    def db_host(self) -> str:
        return self._get("database", "host")

    @property
    def db_port(self) -> int:
        return int(self._get("database", "port", fallback="3306"))

    @property
    def db_name(self) -> str:
        return self._get("database", "database")

    @property
    def db_user(self) -> str:
        return self._get("database", "user")

    @property
    def db_password(self) -> str:
        return self._get("database", "password")

    @property
    def db_charset(self) -> str:
        return self._get("database", "charset", fallback="utf8mb4")

    # --- LLM ---
    @property
    def llm_provider(self) -> str:
        return self._get("llm", "provider", fallback="openai")

    @property
    def llm_api_key(self) -> str:
        return self._get("llm", "api_key", fallback="")

    @property
    def llm_model(self) -> str:
        return self._get("llm", "model", fallback="gpt-4o")

    @property
    def llm_temperature(self) -> float:
        return float(self._get("llm", "temperature", fallback="0"))

    # --- Storage ---
    @property
    def base_path(self) -> Path:
        return BASE_DIR / self._get("storage", "base_path", fallback="storage")

    @property
    def attachments_path(self) -> Path:
        return BASE_DIR / self._get("storage", "attachments_path", fallback="storage/attachments")

    @property
    def manual_uploads_path(self) -> Path:
        return BASE_DIR / self._get("storage", "manual_uploads_path", fallback="storage/manual_uploads")

    @property
    def exported_json_path(self) -> Path:
        return BASE_DIR / self._get("storage", "exported_json_path", fallback="storage/exported_json")

    @property
    def logs_path(self) -> Path:
        return BASE_DIR / self._get("storage", "logs_path", fallback="logs")

    # --- Processing ---
    @property
    def polling_enabled(self) -> bool:
        return self._get("processing", "polling_enabled", fallback="false").lower() == "true"

    @property
    def polling_interval(self) -> int:
        return int(self._get("processing", "polling_interval_seconds", fallback="300"))

    @property
    def save_raw_pdf(self) -> bool:
        return self._get("processing", "save_raw_pdf", fallback="true").lower() == "true"


# Singleton — se instancia al importar el módulo
settings = Settings()
