import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, select
from sqlalchemy.orm import Session
from sqlalchemy.pool import StaticPool

from app.config import get_settings
from app.database.connection import get_app_session
from app.core.security import issue_token
from app.main import app
from app.models.base import Base
from app.models.entities import User, QueryHistory
from app.routers import chat
from app.schemas.chat import QueryPlan, ChatResponse
from app.services.conversations import stored_response
from app.sql.executor import CorrectableQueryError, ExecutionFailed
from app.sql.validator import UnsafeQuery


@pytest.fixture
def setup(monkeypatch):
    monkeypatch.setenv("JWT_SECRET", "test-secret-not-for-production-0123456789")
    monkeypatch.setenv("MAX_SQL_RETRIES", "2")
    get_settings.cache_clear()
    engine = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
    Base.metadata.create_all(engine)
    with Session(engine) as session:
        session.add_all([User(id=i, email=f"user{i}@example.com", name=f"User {i}", password_hash="unused") for i in (1, 2)])
        session.commit()
    def session_override():
        with Session(engine) as session:
            yield session
    app.dependency_overrides[get_app_session] = session_override
    monkeypatch.setattr(chat, "business_engine", lambda: object())
    monkeypatch.setattr(chat, "describe_schema", lambda _: {"database": "querymind_sales", "tables": [{"name": "customers"}]})
    calls = []
    def plan(question, schema, **kwargs):
        calls.append(kwargs)
        return QueryPlan(intent="query", sql="SELECT COUNT(*) FROM customers", explanation="Count customers")
    monkeypatch.setattr(chat, "generate_plan", plan)
    monkeypatch.setattr(chat, "execute_query", lambda *_: {"sql": "SELECT COUNT(*) FROM customers LIMIT 500", "columns": ["total"], "rows": [[8]], "row_count": 1, "duration_ms": 1, "limit_reached": False})
    try:
        yield TestClient(app), {"Authorization": f"Bearer {issue_token(1)}"}, {"Authorization": f"Bearer {issue_token(2)}"}, calls, engine
    finally:
        app.dependency_overrides.clear()
        get_settings.cache_clear()
        engine.dispose()


def test_persistence_and_isolation(setup):
    client, headers, other, calls, engine = setup
    response = client.post("/api/chat", headers=headers, json={"question": "How many customers?"})
    assert response.status_code == 200, response.text
    data = response.json()
    assert data["rows"] == [[8]]
    cid = data["conversation_id"]
    assert calls[0]["history"] == []
    assert client.post("/api/chat", headers=headers, json={"question": "What about Mumbai?", "conversation_id": cid}).status_code == 200
    assert calls[1]["history"][0]["question"] == "How many customers?"
    assert "rows" not in calls[1]["history"][1]
    detail = client.get(f"/api/conversations/{cid}", headers=headers).json()
    assert len(detail["messages"]) == 4
    assert detail["messages"][1]["result"]["rows"] == [[8]]
    assert client.get("/api/conversations", headers=other).json() == []
    assert client.get(f"/api/conversations/{cid}", headers=other).status_code == 404
    assert client.post("/api/chat", headers=other, json={"question": "Show data", "conversation_id": cid}).status_code == 404
    assert client.get("/api/conversations").status_code == 401
    with Session(engine) as session:
        assert len(session.scalars(select(QueryHistory)).all()) == 2
    assert client.post("/api/chat", headers=headers, json={"question": "New chat"}).status_code == 200
    assert calls[-1]["history"] == []


def test_correction_and_validation(setup, monkeypatch):
    client, headers, _, calls, _ = setup
    execute = chat.execute_query
    attempts = []
    def repair(*args):
        attempts.append(args[1])
        if len(attempts) == 1:
            raise CorrectableQueryError("Unknown column")
        return execute(*args)
    monkeypatch.setattr(chat, "execute_query", repair)
    res = client.post("/api/chat", headers=headers, json={"question": "Count customers"})
    assert res.status_code == 200
    assert res.json()["correction_attempts"] == 1
    assert calls[1]["correction"]["error_category"] == "Unknown column"
    def block(*args):
        raise UnsafeQuery("SQL contains a prohibited operation")
    monkeypatch.setattr(chat, "execute_query", block)
    size = len(calls)
    assert client.post("/api/chat", headers=headers, json={"question": "Remove customers"}).status_code == 422
    assert len(calls) == size + 1


def test_bounded_retries(setup, monkeypatch):
    client, headers, _, calls, _ = setup
    def fail(*args):
        raise CorrectableQueryError("Unknown column")
    monkeypatch.setattr(chat, "execute_query", fail)
    assert client.post("/api/chat", headers=headers, json={"question": "Show customers"}).status_code == 400
    assert len(calls) == 3
    def timeout(*args):
        raise ExecutionFailed("Timeout")
    monkeypatch.setattr(chat, "execute_query", timeout)
    assert client.post("/api/chat", headers=headers, json={"question": "Show customers"}).status_code == 400
    assert len(calls) == 4


def test_preview_bound():
    response = ChatResponse(intent="query", explanation="Rows", sql="SELECT * FROM customers",
                            columns=["name"], rows=[["😀" * 4000]] * 100, row_count=100)
    stored = stored_response(response)
    assert len(stored.encode("utf-8")) <= 48000
    assert ChatResponse.model_validate_json(stored).history_preview


def test_insights_api_opt_in_and_history(setup, monkeypatch):
    client, headers, other, calls, _ = setup
    selected = []
    def prioritize(candidates, signals, **kwargs):
        selected.append(signals)
        return ["add_breakdown"]
    monkeypatch.setattr(chat, "prioritize", prioritize)
    # The existing fixture uses a total count of eight, a recognized measure.
    local = client.post("/api/chat", headers=headers, json={"question":"Count customers"}).json()
    assert local["business_insights"]["recommendation_mode"] == "local"
    assert not selected
    cid = local["conversation_id"]
    ai = client.post("/api/chat", headers=headers, json={"question":"Count again", "conversation_id":cid, "ai_recommendations":True}).json()
    assert ai["business_insights"]["recommendation_mode"] == "ai"
    assert len(selected) == 1
    detail = client.get(f"/api/conversations/{cid}", headers=headers).json()
    assert detail["messages"][-1]["result"]["business_insights"] == ai["business_insights"]
    assert client.get(f"/api/conversations/{cid}", headers=other).status_code == 404
    assert all("business_insights" not in entry for entry in calls[-1]["history"])
