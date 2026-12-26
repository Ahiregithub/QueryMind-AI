from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from app.config import get_settings
from app.core.security import current_user
from app.database.connection import app_engine, business_engine, database_status, get_app_session
from app.models.entities import User
from app.services.connections import owned_connection, target_engine
from app.services.schema_analyzer import describe_schema
from app.sql.executor import ExecutionFailed

router = APIRouter(prefix="/api/database", tags=["Database"])


@router.get("/status")
def status(connection_id: int | None = Query(None, gt=0), user: User = Depends(current_user),
           session: Session = Depends(get_app_session)):
    settings = get_settings()
    if connection_id is None:
        business = {"name": settings.business_db_name, **database_status(business_engine)}
    else:
        entry = owned_connection(session, user.id, connection_id)
        try:
            with target_engine(session, user.id, connection_id):
                connected = True
        except HTTPException as exc:
            if exc.status_code == 404:
                raise
            connected = False
        business = {"name": entry.metadata_json["database"], "connected": connected}
    return {"application": {"name": settings.app_db_name, **database_status(app_engine)},
            "business": business}


@router.get("/schema")
def schema(connection_id: int | None = Query(None, gt=0), user: User = Depends(current_user),
           session: Session = Depends(get_app_session)):
    try:
        if connection_id is None:
            return describe_schema(business_engine())
        with target_engine(session, user.id, connection_id) as engine:
            return describe_schema(engine)
    except (ValueError, SQLAlchemyError, ExecutionFailed):
        raise HTTPException(status_code=503, detail="Business database unavailable") from None
