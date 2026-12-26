from contextlib import nullcontext

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from app.config import get_settings
from app.core.security import current_user
from app.database.connection import business_engine, get_app_session
from app.llm.groq_client import LLMUnavailable, generate_plan
from app.models.entities import User
from app.nlp.processor import process_question
from app.schemas.chat import ChatRequest, ChatResponse, SchemaRetrievalInfo
from app.services.schema_analyzer import describe_schema
from app.services.schema_retrieval import retrieve_schema
from app.services.business_insights import analyze_result, ACTIONS
from app.llm.insight_client import prioritize
from app.services.conversations import create_conversation, owned_conversation, context_for, save_turn, conversation_source
from app.services.connections import target_engine
from app.sql.executor import CorrectableQueryError, ExecutionFailed, execute_query
from app.sql.validator import UnsafeQuery, validate_query

router = APIRouter(prefix="/api/chat", tags=["AI Chat"])


@router.post("", response_model=ChatResponse)
def chat(body: ChatRequest, user: User = Depends(current_user), session: Session = Depends(get_app_session)):
    question = process_question(body.question)
    if not question.question:
        raise HTTPException(status_code=422, detail="Enter a question")
    conversation = (owned_conversation(session, user.id, body.conversation_id, lock=True)
                    if body.conversation_id else create_conversation(session, user.id, question.question))
    has_messages, source_id = conversation_source(session, conversation.id)
    if has_messages and source_id != body.connection_id:
        raise HTTPException(409, "This conversation belongs to another database. Start a new chat.")
    history = context_for(session, conversation.id)
    try:
        context = (nullcontext(business_engine()) if body.connection_id is None
                   else target_engine(session, user.id, body.connection_id))
        with context as engine:
            schema = describe_schema(engine)
            response = execute_turn(question, schema, engine, history, conversation.id, body.connection_id, ai_recommendations=body.ai_recommendations)
    except (ValueError, SQLAlchemyError, ExecutionFailed):
        raise HTTPException(status_code=503, detail="Business database unavailable") from None
    save_turn(session, conversation, question.question, response)
    return response


def execute_turn(question, schema, engine, history, conversation_id, connection_id, *, ai_recommendations=False):
    settings = get_settings()
    correction = None
    try:
        for attempt in range(settings.max_sql_retries + 1):
            retrieval = retrieve_schema(schema, question.question, history, correction,
                                        max_tables=settings.schema_rag_max_tables,
                                        max_bytes=settings.schema_rag_max_bytes)
            info = SchemaRetrievalInfo(total_tables=retrieval.total_tables,
                                       selected_tables=list(retrieval.selected_tables),
                                       partial=retrieval.partial, context_bytes=retrieval.bytes_used)
            if not retrieval.selected_tables:
                response = ChatResponse(intent="clarify", dialect=schema.get("dialect", "mysql"),
                                        explanation="No relevant tables fit the schema context. Please specify a table or business field from Schema Explorer.",
                                        conversation_id=conversation_id, connection_id=connection_id,
                                        correction_attempts=attempt, schema_retrieval=info)
                break
            plan = generate_plan(question, retrieval.schema, history=history, correction=correction)
            if plan.intent == "clarify":
                response = ChatResponse(intent="clarify", dialect=schema.get("dialect", "mysql"), explanation=plan.explanation,
                                        conversation_id=conversation_id, connection_id=connection_id, correction_attempts=attempt, schema_retrieval=info)
                break
            if not plan.sql:
                raise UnsafeQuery("AI did not provide a query")
            try:
                # Retrieval is not the authorization boundary. Require a query
                # grounded in its retrieved schema, then validate against the
                # full authorized schema during execution (including retries).
                if retrieval.partial:
                    validate_query(plan.sql, retrieval.schema, settings.max_query_rows)
                # execute_query always validates, including every retry.
                result = execute_query(engine, plan.sql, schema, settings.max_query_rows, settings.query_timeout_seconds)
            except CorrectableQueryError as exc:
                if attempt == settings.max_sql_retries:
                    raise ExecutionFailed("Could not repair the SQL. Try rephrasing your question.") from None
                correction = {"previous_sql": plan.sql, "error_category": str(exc)}
                continue
            summary = (f"The query returned {result['row_count']} row(s)."
                       if result["row_count"] else "No rows matched the query.")
            if result["row_count"] == 1 and len(result["columns"]) == 1:
                value = result["rows"][0][0]
                if value is not None and len(str(value)) <= 100:
                    summary += f" {result['columns'][0][:100]}: {value}."
            if result["limit_reached"]:
                summary += " The configured result cap was reached; more rows may exist."
            insights, candidates, signals = analyze_result(result)
            if ai_recommendations and candidates and signals:
                selected = prioritize(candidates, signals, limit_reached=result["limit_reached"])
                if selected:
                    insights.recommendations = [ACTIONS[i] for i in selected]
                    insights.recommendation_mode = "ai"
                else:
                    insights.recommendation_mode = "fallback"
            response = ChatResponse(intent="query", dialect=schema.get("dialect", "mysql"), explanation=plan.explanation, chart=plan.chart,
                                    conversation_id=conversation_id, connection_id=connection_id, correction_attempts=attempt,
                                    result_summary=summary, schema_retrieval=info, business_insights=insights, **result)
            break
    except LLMUnavailable as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from None
    except UnsafeQuery as exc:
        raise HTTPException(status_code=422, detail=f"Generated SQL was blocked: {exc}") from None
    except ExecutionFailed as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from None
    return response
