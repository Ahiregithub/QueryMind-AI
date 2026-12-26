from fastapi import APIRouter, Depends, HTTPException, Query, Request
from starlette.concurrency import run_in_threadpool
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.config import get_settings
from app.core.security import current_user
from app.database.connection import get_app_session
from app.models.entities import ConnectionMetadata, User
from app.schemas.connections import ConnectionInput
from app.services.uploads import import_dataset, MAX_UPLOAD_BYTES
from app.services.connections import public_connection, save_connection, target_engine, make_target_engine, verify_target

router = APIRouter(prefix="/api/connections", tags=["Connections"])


@router.get("")
def list_connections(user: User = Depends(current_user), session: Session = Depends(get_app_session)):
    settings = get_settings()
    entries = session.scalars(select(ConnectionMetadata).where(
        ConnectionMetadata.user_id == user.id, ConnectionMetadata.dialect.in_(["mysql", "sqlite", "postgresql"]))
        .order_by(ConnectionMetadata.id)).all()
    return {"default": {"id": None, "label": "Default database", "database": settings.business_db_name,
                        "host": settings.business_db_host, "port": settings.business_db_port, "dialect": "mysql"},
            "connections": [public_connection(e) for e in entries],
            "postgresql": {"host": settings.postgres_db_host, "port": settings.postgres_db_port}}


@router.post("/test")
def test_connection(body: ConnectionInput, user: User = Depends(current_user)):
    engine = make_target_engine(body)
    try:
        verify_target(engine, body.database, body.dialect)
    finally:
        engine.dispose()
    return {"connected": True}


@router.post("", status_code=201)
def add_connection(body: ConnectionInput, user: User = Depends(current_user),
                   session: Session = Depends(get_app_session)):
    return save_connection(session, user.id, body)


@router.post("/{connection_id}/test")
def test_saved_connection(connection_id: int, user: User = Depends(current_user),
                          session: Session = Depends(get_app_session)):
    with target_engine(session, user.id, connection_id):
        return {"connected": True}


@router.post("/upload", status_code=201)
async def upload(request: Request, filename: str = Query(min_length=1, max_length=255),
                 user: User = Depends(current_user), session: Session = Depends(get_app_session)):
    # Consume bounded raw file bytes: no multipart dependency needed.
    if request.headers.get("content-type", "").split(";")[0] != "application/octet-stream":
        raise HTTPException(415, "Upload a CSV, XLSX or SQLite file.")
    data = bytearray()
    async for chunk in request.stream():
        if len(data) + len(chunk) > MAX_UPLOAD_BYTES:
            raise HTTPException(413, "Maximum file size is 10 MB.")
        data.extend(chunk)
    return await run_in_threadpool(import_dataset, session, user.id, filename, bytes(data))
