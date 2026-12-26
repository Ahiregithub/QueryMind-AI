from fastapi.testclient import TestClient
from app.core.security import current_user
from app.main import app
from app.routers import chat
from app.schemas.chat import QueryPlan
from app.sql.validator import UnsafeQuery


def test_chat_endpoint_with_stubbed_llm(monkeypatch):
    app.dependency_overrides[current_user] = lambda: object()
    monkeypatch.setattr(chat, "business_engine", lambda: object())
    monkeypatch.setattr(chat, "describe_schema", lambda _: {"database": "querymind_sales", "tables": [{"name": "customers"}]})
    monkeypatch.setattr(chat, "generate_plan", lambda *_: QueryPlan(intent="query", sql="SELECT COUNT(*) FROM customers", explanation="Count customers"))
    monkeypatch.setattr(chat, "execute_query", lambda *_: {"sql": "SELECT COUNT(*) FROM customers LIMIT 500", "columns": ["total"], "rows": [[8]], "row_count": 1, "duration_ms": 1, "limit_reached": False})
    try:
        client = TestClient(app)
        response = client.post("/api/chat", json={"question": "How many customers?"})
        assert response.status_code == 200
        assert response.json()["rows"] == [[8]]
        def block(*_):
            raise UnsafeQuery("SQL contains a prohibited operation")
        monkeypatch.setattr(chat, "execute_query", block)
        response = client.post("/api/chat", json={"question": "Remove customers"})
        assert response.status_code == 422
    finally:
        app.dependency_overrides.clear()
