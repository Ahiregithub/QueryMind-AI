from fastapi import APIRouter, Depends, HTTPException, Response
from pydantic import BaseModel, Field
from sqlalchemy import select, func, delete
from sqlalchemy.orm import Session

from app.core.security import current_user
from app.database.connection import get_app_session
from app.models.entities import Conversation, Message, QueryHistory, User
from app.schemas.chat import ChatResponse
from app.services.conversations import create_conversation, owned_conversation, recent_messages, conversation_source

router = APIRouter(prefix="/api/conversations", tags=["Conversations"])


def metadata(conversation, connection_id=None):
    return {"id": conversation.id, "title": conversation.title, "created_at": conversation.created_at,
            "connection_id": connection_id}


@router.get("")
def list_conversations(user: User = Depends(current_user), session: Session = Depends(get_app_session)):
    conversations = session.scalars(select(Conversation).where(Conversation.user_id == user.id)
                                    .order_by(Conversation.id.desc()).limit(100)).all()
    if not conversations:
        return []
    latest = select(func.max(Message.id)).where(
        Message.conversation_id.in_([c.id for c in conversations]), Message.role == "assistant"
    ).group_by(Message.conversation_id)
    source_ids = {m.conversation_id: ChatResponse.model_validate_json(m.content).connection_id
                  for m in session.scalars(select(Message).where(Message.id.in_(latest)))}
    return [metadata(c, source_ids.get(c.id)) for c in conversations]


@router.post("", status_code=201)
def new_conversation(user: User = Depends(current_user), session: Session = Depends(get_app_session)):
    conversation = create_conversation(session, user.id)
    result = metadata(conversation)
    session.commit()
    return result


@router.get("/{conversation_id}")
def get_conversation(conversation_id: int, user: User = Depends(current_user),
                     session: Session = Depends(get_app_session)):
    conversation = owned_conversation(session, user.id, conversation_id)
    messages = recent_messages(session, conversation.id, 101)
    older_messages = len(messages) > 100
    messages = messages[-100:]
    return {**metadata(conversation, conversation_source(session, conversation.id)[1]), "older_messages": older_messages, "messages": [
        {"id": m.id, "role": m.role, "question": m.content if m.role == "user" else None,
         "result": ChatResponse.model_validate_json(m.content).model_copy(update={"sql": m.generated_sql}) if m.role == "assistant" else None}
        for m in messages
    ]}


class RenameConversation(BaseModel):
    title: str = Field(min_length=1, max_length=200)


@router.patch("/{conversation_id}")
def rename_conversation(conversation_id: int, body: RenameConversation,
                        user: User = Depends(current_user), session: Session = Depends(get_app_session)):
    conversation = owned_conversation(session, user.id, conversation_id, lock=True)
    if not body.title.strip():
        raise HTTPException(422, "Enter a conversation name.")
    conversation.title = body.title.strip()
    result = metadata(conversation, conversation_source(session, conversation.id)[1])
    session.commit()
    return result


@router.delete("/{conversation_id}", status_code=204)
def remove_conversation(conversation_id: int, user: User = Depends(current_user),
                        session: Session = Depends(get_app_session)):
    conversation = owned_conversation(session, user.id, conversation_id, lock=True)
    session.execute(delete(QueryHistory).where(QueryHistory.conversation_id == conversation.id))
    session.execute(delete(Message).where(Message.conversation_id == conversation.id))
    session.delete(conversation)
    session.commit()
    return Response(status_code=204)
