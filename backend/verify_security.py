"""Local demo security smoke check. Creates and removes two unique test users.

Run inside the backend container. No Groq calls, business writes, or existing
user modifications. This is a smoke test, not a comprehensive penetration test.
"""
import secrets
from uuid import uuid4

import httpx
from sqlalchemy import delete
from sqlalchemy.orm import Session

from app.database.connection import app_engine, business_engine
from app.models.entities import User
from app.services.schema_analyzer import describe_schema
from app.sql.executor import ensure_read_only_grants
from app.sql.validator import UnsafeQuery, validate_query


def require(condition, message):
    if not condition:
        raise RuntimeError(message)


def main():
    run_id = uuid4().hex
    emails = [f"security-check-{run_id}-{i}@example.com" for i in range(2)]
    password = secrets.token_urlsafe(24)
    try:
        with httpx.Client(base_url="http://127.0.0.1:8000", timeout=15) as client:
            for path in ("/api/auth/me", "/api/database/schema", "/api/database/status",
                         "/api/conversations", "/api/connections", "/api/analytics"):
                require(client.get(path).status_code == 401, f"Unauthenticated access not blocked: {path}")
            require(client.get("/api/auth/me", headers={"Authorization": "Bearer invalid"}).status_code == 401,
                    "Invalid token not blocked")
            print("Anonymous and invalid-token requests: blocked")
            headers = []
            for email in emails:
                registration = client.post("/api/auth/register", json={"name": "Temporary Security Check", "email": email, "password": password})
                require(registration.status_code == 201, "Test registration failed")
                require("password" not in registration.json() and "password_hash" not in registration.json(), "Password in response")
                login = client.post("/api/auth/login", json={"email": email, "password": password})
                require(login.status_code == 200, "Test login failed")
                headers.append({"Authorization": "Bearer " + login.json()["access_token"]})
            owner, other = headers
            require(client.post("/api/auth/login", json={"email": emails[0], "password": "wrong-password"}).status_code == 401,
                    "Incorrect password not rejected")
            created = client.post("/api/conversations", headers=owner)
            require(created.status_code == 201, "Test conversation creation failed")
            cid = created.json()["id"]
            path = f"/api/conversations/{cid}"
            require(client.get(path, headers=owner).status_code == 200, "Owner access failed")
            require(client.get(path, headers=other).status_code == 404, "Cross-user read not blocked")
            require(client.patch(path, headers=other, json={"title": "Blocked rename"}).status_code == 404,
                    "Cross-user rename not blocked")
            require(client.delete(path, headers=other).status_code == 404, "Cross-user deletion not blocked")
            require(client.post("/api/chat", headers=other, json={"question": "Count customers", "conversation_id": cid}).status_code == 404,
                    "Cross-user chat not blocked")
            require(client.get("/api/conversations", headers=other).json() == [], "Other user's conversation listed")
            require(client.delete(path, headers=owner).status_code == 204, "Owner deletion failed")
            print("Login and conversation ownership checks: OK")
            marker = "test-secret-must-not-be-echoed"
            response = client.post("/api/connections/test", headers=owner,
                                   json={"label": "test", "host": "not-the-approved-host.invalid", "port": 3306,
                                         "database": "test", "username": "reader", "password": marker})
            require(response.status_code == 422 and marker not in response.text, "Invalid endpoint or secret handling failed")
            print("Unapproved database host and secret handling: OK")
        engine = business_engine()
        schema = describe_schema(engine)
        with engine.connect() as conn:
            ensure_read_only_grants(conn, schema["database"])
        for statement in ("DELETE FROM customers", "DROP TABLE customers",
                          "SELECT * FROM customers; SELECT * FROM mysql.user",
                          "SELECT * FROM querymind_app.users"):
            try:
                validate_query(statement, schema, 100)
            except UnsafeQuery:
                continue
            raise RuntimeError("Unsafe SQL was not blocked")
        print("Read-only MySQL grants and destructive/cross-database SQL rejection: OK")
    finally:
        # Exact freshly generated email addresses only. No existing data is
        # selected; schema foreign-key cascades remove any test conversation.
        with Session(app_engine()) as session:
            session.execute(delete(User).where(User.email.in_(emails)))
            session.commit()
        print("Temporary security-check users removed")
    print("Live security smoke checks passed")


if __name__ == "__main__":
    main()
