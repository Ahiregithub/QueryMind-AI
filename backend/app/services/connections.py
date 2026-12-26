"""User-owned MySQL connections limited to an administrator-approved endpoint."""
import json
from contextlib import contextmanager

from cryptography.fernet import Fernet, InvalidToken
from fastapi import HTTPException
from sqlalchemy import create_engine, select
from sqlalchemy.engine import URL
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.pool import NullPool

from app.config import get_settings
from app.models.entities import ConnectionMetadata
from app.schemas.connections import ConnectionInput
from app.sql.executor import ensure_read_only_grants, ExecutionFailed
from app.services.uploads import open_dataset_engine


def encryption():
    key = get_settings().connection_encryption_key.get_secret_value()
    try:
        return Fernet(key.encode("ascii"))
    except (ValueError, TypeError):
        raise HTTPException(503, "Connection encryption is not configured. Run setup_connection_key.py.") from None


def check_target(body: ConnectionInput):
    settings = get_settings()
    # User-controlled network targets would make this server a network proxy.
    if body.host != settings.business_db_host or body.port != settings.business_db_port:
        raise HTTPException(422, "Use the administrator-configured MySQL host and port.")
    if body.database.casefold() in {settings.app_db_name.casefold(), "mysql", "sys", "information_schema", "performance_schema"}:
        raise HTTPException(422, "Application and system databases cannot be connected.")
    if body.username.casefold() in {"root", settings.app_db_user.casefold()}:
        raise HTTPException(422, "Use a dedicated read-only MySQL user.")


def make_target_engine(body: ConnectionInput):
    check_target(body)
    url = URL.create("mysql+pymysql", username=body.username,
                     password=body.password.get_secret_value(), host=body.host, port=body.port,
                     database=body.database, query={"charset": "utf8mb4"})
    return create_engine(url, poolclass=NullPool, hide_parameters=True,
                         connect_args={"connect_timeout": 5, "read_timeout": 10, "write_timeout": 10})


def verify_target(engine, database):
    try:
        with engine.connect() as conn:
            ensure_read_only_grants(conn, database)
            conn.exec_driver_sql("SELECT 1")
    except ExecutionFailed:
        raise HTTPException(422, "The account must have only SELECT access to the selected database.") from None
    except SQLAlchemyError:
        raise HTTPException(422, "Unable to connect. Check database name, credentials and MySQL service.") from None


def owned_connection(session, user_id, connection_id):
    entry = session.scalar(select(ConnectionMetadata).where(
        ConnectionMetadata.id == connection_id, ConnectionMetadata.user_id == user_id,
        ConnectionMetadata.dialect.in_(["mysql", "sqlite"])))
    if entry is None:
        raise HTTPException(404, "Connection not found")
    return entry


def public_connection(entry):
    metadata = entry.metadata_json
    if entry.dialect == "sqlite":
        return {"id": entry.id, "label": entry.label, "dialect": "sqlite",
                "database": metadata["database"], "format": metadata["format"], "tables": metadata["tables"]}
    return {"id": entry.id, "label": entry.label, "dialect": entry.dialect,
            "host": metadata["host"], "port": metadata["port"],
            "database": metadata["database"], "username": metadata["username"]}


def save_connection(session, user_id, body):
    cipher = encryption()
    # Bound storage and avoid accumulating arbitrary saved credentials.
    if len(session.scalars(select(ConnectionMetadata.id).where(
         ConnectionMetadata.user_id == user_id).limit(20)).all()) >= 20:
        raise HTTPException(422, "Maximum of 20 saved connections reached.")
    engine = make_target_engine(body)
    try:
        verify_target(engine, body.database)
    finally:
        engine.dispose()
    data = body.model_dump(exclude={"password", "label"})
    entry = ConnectionMetadata(user_id=user_id, label=body.label.strip() or body.database,
                               dialect="mysql", metadata_json=data)
    session.add(entry)
    session.flush()
    # Bind ciphertext to both the owner and target; do not expose it via API.
    secret = {**data, "owner": user_id, "id": entry.id, "password": body.password.get_secret_value()}
    entry.metadata_json = {**data, "encrypted_credentials": cipher.encrypt(json.dumps(secret).encode()).decode()}
    result = public_connection(entry)
    session.commit()
    return result


@contextmanager
def target_engine(session, user_id, connection_id):
    entry = owned_connection(session, user_id, connection_id)
    data = entry.metadata_json
    if entry.dialect == "sqlite":
        engine = open_dataset_engine(entry)
        try:
            with engine.connect() as conn:
                conn.exec_driver_sql("SELECT 1")
            yield engine
        except SQLAlchemyError:
            raise HTTPException(503, "Uploaded dataset is unavailable.") from None
        finally:
            engine.dispose()
        return
    try:
        secret = json.loads(encryption().decrypt(data["encrypted_credentials"].encode()))
        if secret["owner"] != user_id or secret["id"] != entry.id or any(
                secret[k] != data[k] for k in ("host", "port", "database", "username")):
            raise ValueError()
        body = ConnectionInput(label=entry.label, **{k: secret[k] for k in
                               ("host", "port", "database", "username", "password")})
    except (InvalidToken, ValueError, KeyError, TypeError):
        raise HTTPException(503, "Saved credentials cannot be decrypted. Add the connection again.") from None
    engine = make_target_engine(body)
    try:
        verify_target(engine, body.database)
        yield engine
    finally:
        engine.dispose()
