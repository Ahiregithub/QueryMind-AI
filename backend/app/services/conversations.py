"""Application database persistence. Business rows never enter LLM history."""
from fastapi import HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.entities import Conversation, Message, QueryHistory
from app.schemas.chat import ChatResponse

MAX_STORED_BYTES = 48000
HISTORY_TURNS = 4


def owned_conversation(session: Session, user_id: int, conversation_id: int, *, lock=False):
    statement = select(Conversation).where(
        Conversation.id == conversation_id, Conversation.user_id == user_id
    )
    if lock:
        statement = statement.with_for_update()
    conversation = session.scalar(statement)
    if conversation is None:
        raise HTTPException(status_code=404, detail="Conversation not found")
    return conversation


def create_conversation(session, user_id, title="New analysis"):
    conversation = Conversation(user_id=user_id, title=title[:200])
    session.add(conversation)
    session.flush()
    return conversation


def recent_messages(session, conversation_id, limit):
    return list(reversed(session.scalars(
        select(Message).where(Message.conversation_id == conversation_id)
        .order_by(Message.id.desc()).limit(limit)
    ).all()))


def context_for(session, conversation_id):
    context = []
    for message in recent_messages(session, conversation_id, HISTORY_TURNS * 2):
        item = {"role": message.role}
        if message.role == "assistant":
            response = ChatResponse.model_validate_json(message.content)
            item["explanation"] = response.explanation[:1000]
            item["sql"] = (message.generated_sql or "")[:4000]
            item["row_count"] = response.row_count
        else:
            item["question"] = message.content[:3000]
        context.append(item)
    return context


def stored_response(response):
    # Bound a MySQL TEXT field by serialized UTF-8 bytes, not row count alone.
    preview = response.model_copy(update={"rows": []})
    for row in response.rows[:100]:
        candidate = preview.model_copy(update={"rows": [*preview.rows, row]})
        if len(candidate.model_dump_json().encode("utf-8")) > MAX_STORED_BYTES:
            break
        preview = candidate
    preview.history_preview = len(preview.rows) < len(response.rows)
    if len(preview.model_dump_json().encode("utf-8")) > MAX_STORED_BYTES:
        preview.columns = []
        preview.rows = []
        preview.chart = "none"
        preview.history_preview = True
    if len(preview.model_dump_json().encode("utf-8")) > MAX_STORED_BYTES:
        preview.sql = None  # SQL is also stored in generated_sql.
    if len(preview.model_dump_json().encode("utf-8")) > MAX_STORED_BYTES:
        preview.business_insights = None
    return preview.model_dump_json()


def save_turn(session, conversation, question, response):
    if conversation.title == "New analysis":
        conversation.title = question[:200]
    session.add(Message(conversation_id=conversation.id, role="user", content=question))
    session.add(Message(conversation_id=conversation.id, role="assistant",
                        content=stored_response(response), generated_sql=response.sql))
    if response.sql:
        session.add(QueryHistory(conversation_id=conversation.id, sql_text=response.sql,
                                 status="success", duration_ms=response.duration_ms,
                                 row_count=response.row_count))
    session.commit()


def conversation_source(session, conversation_id):
    latest = session.scalar(select(Message).where(
        Message.conversation_id == conversation_id, Message.role == "assistant"
    ).order_by(Message.id.desc()).limit(1))
    return (latest is not None,
            ChatResponse.model_validate_json(latest.content).connection_id if latest else None)
