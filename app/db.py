"""
Configuración de SQLAlchemy: engine, sesión y base declarativa.
Usa MySQL (misma BD synvia del proyecto Genuvia).
"""
from sqlalchemy import create_engine, event
from sqlalchemy.engine import URL
from sqlalchemy.orm import sessionmaker, DeclarativeBase

from app.config import settings


def _build_db_url() -> URL:
    return URL.create(
        drivername="mysql+pymysql",
        username=settings.db_user,
        password=settings.db_password,
        host=settings.db_host,
        port=settings.db_port,
        database=settings.db_name,
        query={"charset": settings.db_charset},
    )


engine = create_engine(
    _build_db_url(),
    pool_pre_ping=True,       # detecta conexiones muertas
    pool_recycle=3600,        # recicla conexiones cada 1h
    pool_size=5,
    max_overflow=10,
    echo=False,               # True para ver SQL en consola
)

SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)


class Base(DeclarativeBase):
    pass


def get_db():
    """Dependency de FastAPI: entrega sesión y cierra al terminar."""
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()
