from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.exc import SQLAlchemyError

from app.config import get_settings
from app.core.security import current_user
from app.database.connection import business_engine
from app.llm.groq_client import LLMUnavailable, generate_plan
from app.nlp.processor import process_question
from app.schemas.chat import ChatRequest, ChatResponse
from app.services.schema_analyzer import describe_schema
from app.sql.executor import ExecutionFailed, execute_query
from app.sql.validator import UnsafeQuery

router = APIRouter(prefix="/api/chat", tags=["AI Chat"], dependencies=[Depends(current_user)])


@router.post("", response_model=ChatResponse)
def chat(body: ChatRequest):
    question = process_question(body.question)
    if not question.question:
        raise HTTPException(status_code=422, detail="Enter a question")
    try:
        engine = business_engine()
        schema = describe_schema(engine)
    except (ValueError, SQLAlchemyError):
        raise HTTPException(status_code=503, detail="Business database unavailable") from None
    settings = get_settings()
    try:
        plan = generate_plan(question, schema)
        if plan.intent == "clarify":
            return ChatResponse(intent="clarify", explanation=plan.explanation)
        if not plan.sql:
            raise UnsafeQuery("AI did not provide a query")
        result = execute_query(engine, plan.sql, schema, settings.max_query_rows, settings.query_timeout_seconds)
    except LLMUnavailable as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from None
    except UnsafeQuery as exc:
        raise HTTPException(status_code=422, detail=f"Generated SQL was blocked: {exc}") from None
    except ExecutionFailed as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from None
    return ChatResponse(intent="query", explanation=plan.explanation, chart=plan.chart, **result)
