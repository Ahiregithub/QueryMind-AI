from fastapi import APIRouter, Depends
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.security import current_user
from app.database.connection import get_app_session
from app.models.entities import Conversation, User
from app.schemas.chat import ChatResponse
from app.services.conversations import create_conversation, owned_conversation, recent_messages

router = APIRouter(prefix="/api/conversations", tags=["Conversations"])


def metadata(conversation):
    return {"id": conversation.id, "title": conversation.title, "created_at": conversation.created_at}


@router.get("")
def list_conversations(user: User = Depends(current_user), session: Session = Depends(get_app_session)):
    conversations = session.scalars(select(Conversation).where(Conversation.user_id == user.id)
                                    .order_by(Conversation.id.desc()).limit(100)).all()
    return [metadata(c) for c in conversations]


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
    return {**metadata(conversation), "older_messages": older_messages, "messages": [
        {"id": m.id, "role": m.role, "question": m.content if m.role == "user" else None,
         "result": ChatResponse.model_validate_json(m.content).model_copy(update={"sql": m.generated_sql}) if m.role == "assistant" else None}
        for m in messages
    ]}
