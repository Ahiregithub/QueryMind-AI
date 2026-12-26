from fastapi import APIRouter, Depends
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.config import get_settings
from app.core.security import current_user
from app.database.connection import get_app_session
from app.models.entities import ConnectionMetadata, User
from app.schemas.connections import ConnectionInput
from app.services.connections import public_connection, save_connection, target_engine, make_target_engine, verify_target

router = APIRouter(prefix="/api/connections", tags=["Connections"])


@router.get("")
def list_connections(user: User = Depends(current_user), session: Session = Depends(get_app_session)):
    settings = get_settings()
    entries = session.scalars(select(ConnectionMetadata).where(
        ConnectionMetadata.user_id == user.id, ConnectionMetadata.dialect == "mysql")
        .order_by(ConnectionMetadata.id)).all()
    return {"default": {"id": None, "label": "Default database", "database": settings.business_db_name,
                        "host": settings.business_db_host, "port": settings.business_db_port, "dialect": "mysql"},
            "connections": [public_connection(e) for e in entries]}


@router.post("/test")
def test_connection(body: ConnectionInput, user: User = Depends(current_user)):
    engine = make_target_engine(body)
    try:
        verify_target(engine, body.database)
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
