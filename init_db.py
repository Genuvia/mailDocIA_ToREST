"""
Inicialización de la base de datos.

Ejecutar UNA VEZ antes de arrancar la aplicación:
  python init_db.py

Hace:
  1. Lee/valida config.ini (parcialmente — permite que falte el hash todavía)
  2. Pide contraseña de acceso y genera hash bcrypt
  3. Genera session_secret aleatorio
  4. Escribe ambos en config.ini
  5. Crea las tablas en MySQL (prefijo mdr_)
  6. Inserta configuración funcional default en mdr_app_config
"""
import configparser
import json
import os
import secrets
import sys
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent


def _read_config() -> configparser.ConfigParser:
    cfg = configparser.ConfigParser()
    config_path = BASE_DIR / "config.ini"
    if not config_path.exists():
        print(f"ERROR: No se encontró {config_path}")
        print("Copiá config.ini de ejemplo y completá los datos de BD.")
        sys.exit(1)
    cfg.read(config_path, encoding="utf-8")
    return cfg


def _write_config(cfg: configparser.ConfigParser):
    config_path = BASE_DIR / "config.ini"
    with open(config_path, "w", encoding="utf-8") as f:
        cfg.write(f)


def _setup_security(cfg: configparser.ConfigParser):
    """Genera password_hash y session_secret si no están configurados."""
    try:
        import bcrypt as _bcrypt
    except ImportError:
        print("ERROR: bcrypt no instalado. Ejecutá: pip install bcrypt")
        sys.exit(1)

    current_hash = cfg.get("security", "password_hash", fallback="")
    if not current_hash or current_hash.startswith("REPLACE"):
        print("\n=== Configuración de contraseña de acceso ===")
        import getpass
        while True:
            pwd = getpass.getpass("Ingresá la contraseña de acceso a la UI: ")
            pwd2 = getpass.getpass("Repetí la contraseña: ")
            if pwd == pwd2:
                break
            print("Las contraseñas no coinciden. Intentá de nuevo.")
        hashed = _bcrypt.hashpw(pwd.encode("utf-8"), _bcrypt.gensalt(12)).decode()
        cfg.set("security", "password_hash", hashed)
        print("Hash generado y guardado en config.ini.")
    else:
        print("password_hash ya configurado, se preserva.")

    current_secret = cfg.get("security", "session_secret", fallback="")
    if not current_secret or current_secret.startswith("REPLACE"):
        secret = secrets.token_urlsafe(48)
        cfg.set("security", "session_secret", secret)
        print("session_secret generado y guardado en config.ini.")
    else:
        print("session_secret ya configurado, se preserva.")


def _create_tables():
    """Crea las tablas en MySQL usando SQLAlchemy."""
    # Recargar settings después de escribir el config
    import importlib
    import app.config as config_mod
    importlib.reload(config_mod)

    from app.db import Base, engine
    from app import models  # importar para registrar los modelos en Base

    print("\n=== Creando tablas en MySQL ===")
    print(f"  Host: {config_mod.settings.db_host}:{config_mod.settings.db_port}")
    print(f"  DB:   {config_mod.settings.db_name}")

    try:
        Base.metadata.create_all(bind=engine)
        print("Tablas creadas (o ya existían):")
        for table_name in Base.metadata.tables.keys():
            print(f"  ✓ {table_name}")
    except Exception as exc:
        print(f"ERROR creando tablas: {exc}")
        sys.exit(1)


def _insert_default_config():
    """Inserta la configuración funcional default si no existe."""
    from app.db import SessionLocal
    from app.models import AppConfig
    from app.schemas import DEFAULT_APP_CONFIG

    db = SessionLocal()
    try:
        existing = db.query(AppConfig).first()
        if existing:
            print("\nmdr_app_config ya tiene datos. No se sobreescribe.")
            return
        row = AppConfig(config_json=json.dumps(DEFAULT_APP_CONFIG, ensure_ascii=False))
        db.add(row)
        db.commit()
        print("\nConfiguración funcional default insertada en mdr_app_config.")
        print("Podés editarla desde la UI en /config")
    except Exception as exc:
        print(f"ERROR insertando config default: {exc}")
        db.rollback()
    finally:
        db.close()


def main():
    print("=" * 60)
    print("  PDF Mail Processor — Inicialización")
    print("=" * 60)

    cfg = _read_config()
    _setup_security(cfg)
    _write_config(cfg)

    _create_tables()
    _insert_default_config()

    print("\n" + "=" * 60)
    print("Inicialización completada.")
    print("Para arrancar la aplicación:")
    print("  uvicorn app.main:app --host 127.0.0.1 --port 8000 --reload")
    print("=" * 60)


if __name__ == "__main__":
    main()
