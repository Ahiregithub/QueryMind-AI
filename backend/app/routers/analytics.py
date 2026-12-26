from fastapi import APIRouter, Depends
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.security import current_user
from app.database.connection import get_app_session
from app.models.entities import Conversation, QueryHistory, User

router = APIRouter(prefix="/api/analytics", tags=["Analytics"])


@router.get("")
def analytics(user: User = Depends(current_user), session: Session = Depends(get_app_session)):
    # Only successful executions were recorded historically; no invented error-rate metric.
    scope = (Conversation.user_id == user.id, QueryHistory.status == "success")
    count, returned, average = session.execute(
        select(func.count(QueryHistory.id), func.coalesce(func.sum(QueryHistory.row_count), 0),
               func.avg(QueryHistory.duration_ms))
        .join(Conversation, QueryHistory.conversation_id == Conversation.id).where(*scope)
    ).one()
    conversations = session.scalar(select(func.count(Conversation.id)).where(Conversation.user_id == user.id))
    recent = session.execute(select(QueryHistory, Conversation.title)
        .join(Conversation, QueryHistory.conversation_id == Conversation.id)
        .where(*scope).order_by(QueryHistory.id.desc()).limit(100)).all()
    return {"successful_queries": count, "returned_rows": int(returned),
            "average_duration_ms": round(float(average), 1) if average is not None else None,
            "conversations": conversations,
            "recent": [{"id": q.id, "conversation_id": q.conversation_id, "title": title,
                        "sql": q.sql_text, "row_count": q.row_count, "duration_ms": q.duration_ms,
                        "created_at": q.created_at} for q, title in recent]}
