"""Exercise the security verifier against real FastAPI routes and isolated data."""
from unittest.mock import MagicMock

from fastapi.testclient import TestClient
from sqlalchemy import create_engine, select
from sqlalchemy.orm import Session
from sqlalchemy.pool import StaticPool

import verify_security
from app.config import get_settings
from app.database.connection import get_app_session
from app.main import app
from app.models.base import Base
from app.models.entities import User


def test_security_smoke_verifier(monkeypatch, capsys):
    monkeypatch.setenv("JWT_SECRET", "temporary-security-test-secret-0123456789")
    get_settings.cache_clear()
    engine = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
    Base.metadata.create_all(engine)
    with Session(engine) as session:
        session.add(User(email="existing@example.com", name="Existing", password_hash="untouched"))
        session.commit()

    def session_override():
        with Session(engine) as session:
            yield session

    app.dependency_overrides[get_app_session] = session_override
    business = MagicMock()
    conn = business.connect.return_value.__enter__.return_value
    conn.exec_driver_sql.return_value.scalars.return_value.all.return_value = [
        "GRANT USAGE ON *.* TO `reader`@`%`",
        "GRANT SELECT ON `querymind_sales`.* TO `reader`@`%`",
    ]
    client = TestClient(app)
    monkeypatch.setattr(verify_security.httpx, "Client", lambda **_: client)
    monkeypatch.setattr(verify_security, "app_engine", lambda: engine)
    monkeypatch.setattr(verify_security, "business_engine", lambda: business)
    monkeypatch.setattr(verify_security, "describe_schema", lambda _: {
        "database": "querymind_sales", "tables": [{"name": "customers"}]
    })
    try:
        verify_security.main()
        assert "Live security smoke checks passed" in capsys.readouterr().out
        with Session(engine) as session:
            assert session.scalars(select(User.email)).all() == ["existing@example.com"]
    finally:
        app.dependency_overrides.clear()
        get_settings.cache_clear()
        engine.dispose()
