import csv
import io

import pytest
from fastapi.testclient import TestClient
from openpyxl import load_workbook
from sqlalchemy import create_engine, select
from sqlalchemy.orm import Session
from sqlalchemy.pool import StaticPool

from app.config import get_settings
from app.core.security import issue_token
from app.database.connection import get_app_session
from app.main import app
from app.models.base import Base
from app.models.entities import Conversation, Message, QueryHistory, User


@pytest.fixture
def env(monkeypatch):
    monkeypatch.setenv("JWT_SECRET", "test-secret-analytics-exports-0123456789")
    get_settings.cache_clear()
    engine = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
    Base.metadata.create_all(engine)
    with Session(engine) as session:
        session.add_all([User(id=i, name=f"User {i}", email=f"user{i}@example.com", password_hash="unused") for i in (1, 2)])
        session.flush()
        session.add_all([Conversation(id=i, user_id=i, title=f"Query {i}") for i in (1,2)])
        session.flush()
        session.add_all([QueryHistory(conversation_id=1, sql_text="SELECT * FROM customers", status="success", duration_ms=10, row_count=5),
                         QueryHistory(conversation_id=1, sql_text="SELECT * FROM orders", status="success", duration_ms=30, row_count=7),
                         QueryHistory(conversation_id=2, sql_text="SELECT * FROM private", status="success", duration_ms=100, row_count=999)])
        session.add(Message(conversation_id=1, role="user", content="Show customers"))
        session.commit()
    def session_override():
        with Session(engine) as session:
            yield session
    app.dependency_overrides[get_app_session] = session_override
    try:
        yield TestClient(app), {"Authorization": f"Bearer {issue_token(1)}"}, {"Authorization": f"Bearer {issue_token(2)}"}, engine
    finally:
        app.dependency_overrides.clear()
        get_settings.cache_clear()
        engine.dispose()


def test_analytics_and_chat_management(env):
    client, headers, other, engine = env
    assert client.get("/api/analytics").status_code == 401
    res = client.get("/api/analytics", headers=headers).json()
    assert res["successful_queries"] == 2
    assert res["returned_rows"] == 12
    assert res["average_duration_ms"] == 20
    assert len(res["recent"]) == 2
    assert "private" not in str(res)
    assert client.patch("/api/conversations/1", headers=other, json={"title":"stolen"}).status_code == 404
    assert client.delete("/api/conversations/1", headers=other).status_code == 404
    assert client.patch("/api/conversations/1", headers=headers, json={"title":"  "}).status_code == 422
    res = client.patch("/api/conversations/1", headers=headers, json={"title":"Sales"}).json()
    assert res["title"] == "Sales"
    assert client.delete("/api/conversations/1", headers=headers).status_code == 204
    assert client.get("/api/conversations/1", headers=headers).status_code == 404
    with Session(engine) as session:
        assert not session.scalars(select(Message).where(Message.conversation_id==1)).all()
        assert len(session.scalars(select(QueryHistory)).all()) == 1
    assert client.get("/api/analytics", headers=headers).json()["successful_queries"] == 0


def test_csv_and_excel_safe_export(env):
    client, headers, _, _ = env
    payload = {"columns":["=header","value","number","id"], "rows":[["=1+2","  +SOMETHING",42,"001"],["normal",None,-1,1234567890123456789]]}
    assert client.post("/api/exports/csv", json=payload).status_code == 401
    result = client.post("/api/exports/csv", headers=headers, json=payload)
    assert result.status_code == 200, result.text
    assert result.headers["cache-control"] == "no-store"
    rows = list(csv.reader(io.StringIO(result.content.decode("utf-8-sig"))))
    assert rows[0][0] == "'=header"
    assert rows[1] == ["'=1+2", "'  +SOMETHING", "42", "001"]
    assert rows[2][2] == "-1"
    result = client.post("/api/exports/xlsx", headers=headers, json=payload)
    assert result.status_code == 200, result.text
    workbook = load_workbook(io.BytesIO(result.content))
    sheet = workbook.active
    assert sheet["A1"].data_type == "s"
    assert sheet["A2"].value == "=1+2" and sheet["A2"].data_type == "s"
    assert sheet["D2"].value == "001"
    assert sheet["C2"].value == 42
    assert sheet["D3"].value == "1234567890123456789"
    workbook.close()


@pytest.mark.parametrize("payload", [{"columns":["x"],"rows":[[1,2]]},
                                    {"columns":[],"rows":[]},
                                    {"columns":["x"],"rows":[[{"x":1}]]}])
def test_invalid_export(env,payload):
    client, headers, _, _ = env
    assert client.post("/api/exports/xlsx", headers=headers, json=payload).status_code == 422
