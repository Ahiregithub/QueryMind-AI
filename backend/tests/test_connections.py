from unittest.mock import MagicMock

import pytest
from cryptography.fernet import Fernet
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import Session
from sqlalchemy.pool import StaticPool

from app.config import get_settings
from app.core.security import issue_token
from app.database.connection import get_app_session
from app.main import app
from app.models.base import Base
from app.models.entities import ConnectionMetadata, User
from app.routers import chat, database
from app.schemas.chat import QueryPlan
from app.services import connections


@pytest.fixture
def env(monkeypatch):
    monkeypatch.setenv("JWT_SECRET", "testing-only-signing-secret-with-32-characters")
    monkeypatch.setenv("CONNECTION_ENCRYPTION_KEY", Fernet.generate_key().decode())
    monkeypatch.setenv("BUSINESS_DB_HOST", "127.0.0.1")
    monkeypatch.setenv("BUSINESS_DB_PORT", "3306")
    monkeypatch.setenv("APP_DB_NAME", "querymind_app")
    monkeypatch.setenv("APP_DB_USER", "querymind_app_user")
    get_settings.cache_clear()
    engine = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
    Base.metadata.create_all(engine)
    with Session(engine) as session:
        session.add_all([User(id=i, name=f"User {i}", email=f"user{i}@example.com", password_hash="unused") for i in (1, 2)])
        session.commit()
    def override():
        with Session(engine) as session:
            yield session
    app.dependency_overrides[get_app_session] = override
    mysql = MagicMock()
    conn = mysql.connect.return_value.__enter__.return_value
    grant = ["GRANT USAGE ON *.* TO `college_reader`@`localhost`",
             "GRANT SELECT ON `college`.* TO `college_reader`@`localhost`"]
    conn.exec_driver_sql.return_value.scalars.return_value.all.return_value = grant
    mock_create = MagicMock(return_value=mysql)
    monkeypatch.setattr(connections, "create_engine", mock_create)
    monkeypatch.setattr(chat, "describe_schema", lambda _: {"database": "college", "tables": [{"name": "students"}]})
    monkeypatch.setattr(database, "describe_schema", lambda _: {"database": "college", "tables": [{"name": "students"}]})
    def plan(*args, **kwargs):
        return QueryPlan(intent="query", sql="SELECT COUNT(*) FROM students", explanation="Count students")
    monkeypatch.setattr(chat, "generate_plan", plan)
    def execute(engine, *args):
        assert engine is mysql
        return {"sql": "SELECT COUNT(*) FROM students LIMIT 500", "rows": [[7]], "columns": ["total"],
                "row_count": 1, "duration_ms": 3, "limit_reached": False}
    monkeypatch.setattr(chat, "execute_query", execute)
    try:
        yield TestClient(app), {"Authorization": f"Bearer {issue_token(1)}"}, {"Authorization": f"Bearer {issue_token(2)}"}, engine, mysql, mock_create, grant
    finally:
        app.dependency_overrides.clear()
        get_settings.cache_clear()
        engine.dispose()


PAYLOAD = {"label": "College", "host": "127.0.0.1", "port": 3306, "database": "college",
           "username": "college_reader", "password": "fake-password-only-for-tests"}


def test_encrypted_connection_and_isolated_chat(env):
    client, headers, other, engine, mysql, create, grant = env
    assert client.post("/api/connections/test", headers=headers, json=PAYLOAD).json() == {"connected": True}
    res = client.post("/api/connections", headers=headers, json=PAYLOAD)
    assert res.status_code == 201, res.text
    data = res.json()
    cid = data["id"]
    assert "password" not in res.text and "encrypted_credentials" not in res.text
    with Session(engine) as session:
        entry = session.get(ConnectionMetadata, cid)
        assert PAYLOAD["password"] not in str(entry.metadata_json)
        assert "encrypted_credentials" in entry.metadata_json
    assert client.get("/api/connections", headers=other).json()["connections"] == []
    assert client.post(f"/api/connections/{cid}/test", headers=other).status_code == 404
    assert client.get(f"/api/database/schema?connection_id={cid}", headers=other).status_code == 404
    assert client.post("/api/chat", headers=other, json={"question": "Count", "connection_id": cid}).status_code == 404
    assert client.get(f"/api/database/schema?connection_id={cid}", headers=headers).json()["database"] == "college"
    res = client.post("/api/chat", headers=headers, json={"question": "Count students", "connection_id": cid})
    assert res.status_code == 200, res.text
    chat_id = res.json()["conversation_id"]
    assert res.json()["rows"] == [[7]]
    assert res.json()["connection_id"] == cid
    assert client.get("/api/conversations", headers=headers).json()[0]["connection_id"] == cid
    assert client.post("/api/chat", headers=headers, json={"question": "Follow up", "conversation_id": chat_id}).status_code == 409
    assert client.post("/api/chat", headers=headers, json={"question": "Follow up", "conversation_id": chat_id, "connection_id": cid}).status_code == 200
    assert mysql.dispose.called
    assert create.call_args.args[0].database == "college"


@pytest.mark.parametrize("field,value", [("host","example.com"), ("port",3307), ("database","mysql"),
                                         ("database","querymind_app"), ("username","root"),
                                         ("username","querymind_app_user")])
def test_disallowed_connections_never_open_socket(env, field, value):
    client, headers, _, _, _, create, _ = env
    assert client.post("/api/connections/test", headers=headers, json={**PAYLOAD, field:value}).status_code == 422
    create.assert_not_called()


def test_overprivileged_account_rejected(env):
    client, headers, _, engine, mysql, _, grants = env
    grants.append("GRANT INSERT ON `college`.* TO `college_reader`@`localhost`")
    assert client.post("/api/connections", headers=headers, json=PAYLOAD).status_code == 422
    assert client.get("/api/connections", headers=headers).json()["connections"] == []


def test_tampered_credentials_are_rejected(env):
    client, headers, _, engine, _, create, _ = env
    cid = client.post("/api/connections", headers=headers, json=PAYLOAD).json()["id"]
    with Session(engine) as session:
        entry = session.get(ConnectionMetadata, cid)
        entry.metadata_json = {**entry.metadata_json, "database": "other_database"}
        session.commit()
    create.reset_mock()
    assert client.post(f"/api/connections/{cid}/test", headers=headers).status_code == 503
    create.assert_not_called()


def test_postgres_connection_owner_and_encryption(env, monkeypatch):
    from app.sql.executor import POSTGRES_ROLE_CHECK, POSTGRES_WRITE_CHECK, POSTGRES_READ_CHECK
    client, headers, other, engine, target, create, _ = env
    monkeypatch.setenv("POSTGRES_DB_HOST", "127.0.0.1")
    monkeypatch.setenv("POSTGRES_DB_PORT", "5432")
    get_settings.cache_clear()
    def execute(sql):
        result = MagicMock()
        if sql == POSTGRES_ROLE_CHECK:
            result.scalar.return_value = True
        elif sql == POSTGRES_WRITE_CHECK:
            result.scalar.return_value = False
        elif sql == POSTGRES_READ_CHECK:
            result.scalars.return_value.all.return_value = ["students"]
        return result
    target.connect.return_value.__enter__.return_value.exec_driver_sql.side_effect = execute
    payload = {**PAYLOAD, "dialect":"postgresql", "port":5432}
    response = client.post("/api/connections", headers=headers, json=payload)
    assert response.status_code == 201, response.text
    cid = response.json()["id"]
    assert response.json()["dialect"] == "postgresql"
    assert create.call_args.args[0].drivername == "postgresql+psycopg"
    with Session(engine) as session:
        entry = session.get(ConnectionMetadata, cid)
        assert payload["password"] not in str(entry.metadata_json)
    assert client.post(f"/api/connections/{cid}/test", headers=other).status_code == 404
    assert client.post(f"/api/connections/{cid}/test", headers=headers).status_code == 200
    assert client.post("/api/connections/test", headers=headers, json={**payload,"port":5433}).status_code == 422
