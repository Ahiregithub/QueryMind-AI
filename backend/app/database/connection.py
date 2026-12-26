from collections.abc import Generator
from functools import lru_cache

from fastapi import HTTPException
from sqlalchemy import create_engine, text
from sqlalchemy.engine import Engine, URL
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from app.config import get_settings


def make_engine(business: bool) -> Engine:
    settings = get_settings()
    settings.check_database(business)
    prefix = "business" if business else "app"
    url = URL.create(
        "mysql+pymysql",
        username=getattr(settings, f"{prefix}_db_user"),
        password=getattr(settings, f"{prefix}_db_password").get_secret_value(),
        host=getattr(settings, f"{prefix}_db_host"),
        port=getattr(settings, f"{prefix}_db_port"),
        database=getattr(settings, f"{prefix}_db_name"),
        query={"charset": "utf8mb4"},
    )
    return create_engine(
        url, pool_pre_ping=True, pool_size=5, max_overflow=2,
        pool_recycle=1800,
        connect_args={"connect_timeout": 5, "read_timeout": 10, "write_timeout": 10},
    )


@lru_cache
def app_engine() -> Engine:
    return make_engine(False)


@lru_cache
def business_engine() -> Engine:
    return make_engine(True)


def database_status(engine_factory) -> dict:
    try:
        engine = engine_factory()
        with engine.connect() as connection:
            connection.execute(text("SELECT 1"))
        return {"connected": True}
    except (SQLAlchemyError, ValueError):
        return {"connected": False}


def get_app_session() -> Generator[Session, None, None]:
    try:
        engine = app_engine()
    except (ValueError, SQLAlchemyError):
        raise HTTPException(status_code=503, detail="Application database is not configured")
    with Session(engine) as session:
        try:
            yield session
        except SQLAlchemyError:
            session.rollback()
            raise HTTPException(status_code=503, detail="Application database unavailable")
