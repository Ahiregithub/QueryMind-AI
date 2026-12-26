from fastapi.testclient import TestClient
from sqlalchemy import create_engine, text
from sqlalchemy.orm import Session
from sqlalchemy.pool import StaticPool

from app.config import get_settings
from app.database.connection import get_app_session
from app.main import app
from app.models.base import Base
from app.services.schema_analyzer import describe_schema
from app.routers import database


def test_auth_and_schema(monkeypatch):
    monkeypatch.setenv("JWT_SECRET", "test-secret-not-for-production-0123456789")
    get_settings.cache_clear()
    engine = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
    business = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
    Base.metadata.create_all(engine)
    with business.begin() as conn:
        conn.execute(text("CREATE TABLE customers (id INTEGER PRIMARY KEY, name TEXT NOT NULL)"))
        conn.execute(text("CREATE TABLE orders (id INTEGER PRIMARY KEY, customer_id INTEGER NOT NULL REFERENCES customers(id))"))
    def session_override():
        with Session(engine) as session:
            yield session
    app.dependency_overrides[get_app_session] = session_override
    monkeypatch.setattr(database, "business_engine", lambda: business)
    monkeypatch.setattr(database, "app_engine", lambda: engine)
    try:
        client = TestClient(app)
        assert client.get("/api/database/schema").status_code == 401
        payload = {"name": "Demo", "email": "demo@example.com", "password": "a-long-test-password"}
        created = client.post("/api/auth/register", json=payload)
        assert created.status_code == 201, created.text
        assert "password" not in created.json()
        assert client.post("/api/auth/register", json=payload).status_code == 409
        assert client.post("/api/auth/login", json={"email": payload["email"], "password": "wrong"}).status_code == 401
        res = client.post("/api/auth/login", json={"email": payload["email"], "password": payload["password"]})
        assert res.status_code == 200
        token = res.json()["access_token"]
        headers = {"Authorization": f"Bearer {token}"}
        assert client.get("/api/auth/me", headers=headers).json()["email"] == payload["email"]
        assert client.get("/api/auth/me", headers={"Authorization": "Bearer invalid"}).status_code == 401
        status = client.get("/api/database/status", headers=headers)
        assert status.json()["business"]["connected"] is True
        schema = client.get("/api/database/schema", headers=headers).json()
        assert schema["table_count"] == 2
        assert schema["relationships"][0]["target_table"] == "customers"
        with Session(engine) as session:
            from app.models.entities import User
            user = session.get(User, 1)
            assert user.password_hash != payload["password"]
            assert user.password_hash.startswith("$argon2")
    finally:
        app.dependency_overrides.clear()
        get_settings.cache_clear()
        engine.dispose()
        business.dispose()


def test_schema_analyzer_primary_key():
    engine = create_engine("sqlite://")
    with engine.begin() as conn:
        conn.execute(text("CREATE TABLE products (id INTEGER PRIMARY KEY, name TEXT NOT NULL)"))
    data = describe_schema(engine)
    assert data["tables"][0]["primary_key"] == ["id"]
    assert data["tables"][0]["columns"][0]["primary_key"] is True
    engine.dispose()
