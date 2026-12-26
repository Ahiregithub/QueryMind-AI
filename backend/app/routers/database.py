from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.exc import SQLAlchemyError

from app.config import get_settings
from app.core.security import current_user
from app.database.connection import app_engine, business_engine, database_status
from app.services.schema_analyzer import describe_schema

router = APIRouter(prefix="/api/database", tags=["Database"], dependencies=[Depends(current_user)])


@router.get("/status")
def status():
    settings = get_settings()
    return {
        "application": {"name": settings.app_db_name, **database_status(app_engine)},
        "business": {"name": settings.business_db_name, **database_status(business_engine)},
    }


@router.get("/schema")
def schema():
    try:
        return describe_schema(business_engine())
    except (ValueError, SQLAlchemyError):
        raise HTTPException(status_code=503, detail="Business database unavailable")
