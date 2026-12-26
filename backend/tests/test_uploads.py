import io
import sqlite3
from zipfile import ZipFile

import pytest
from fastapi.testclient import TestClient
from openpyxl import Workbook
from sqlalchemy import create_engine, select
from sqlalchemy.orm import Session
from sqlalchemy.pool import StaticPool

from app.config import get_settings
from app.core.security import issue_token
from app.database.connection import get_app_session
from app.main import app
from app.models.base import Base
from app.models.entities import ConnectionMetadata, User
from app.routers import chat
from app.schemas.chat import QueryPlan
from app.services.uploads import open_dataset_engine
from app.services.schema_analyzer import describe_schema
from app.sql.executor import execute_query, execute_sqlite, ExecutionFailed
from app.sql.validator import UnsafeQuery


@pytest.fixture
def env(monkeypatch, tmp_path):
    monkeypatch.setenv("JWT_SECRET", "test-signing-secret-uploads-0123456789")
    monkeypatch.setenv("UPLOAD_DIRECTORY", str(tmp_path / "datasets"))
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
    try:
        yield TestClient(app), {"Authorization": f"Bearer {issue_token(1)}"}, {"Authorization": f"Bearer {issue_token(2)}"}, engine, tmp_path
    finally:
        app.dependency_overrides.clear()
        get_settings.cache_clear()
        engine.dispose()


def upload(client, headers, name, content):
    return client.post("/api/connections/upload", params={"filename": name},
                       headers={**headers, "Content-Type": "application/octet-stream"}, content=content)


CSV = b"Customer ID,City,Revenue,Order Date\n001,Mumbai,50.5,2025-01-10\n002,Pune,20,2025-02-01\n003,Mumbai,29.5,2025-01-20\n"


def test_upload_real_sqlite_chat(env, monkeypatch):
    client, headers, other, engine, path = env
    response = upload(client, headers, "sales.csv", CSV)
    assert response.status_code == 201, response.text
    data = response.json()
    cid = data["id"]
    assert data["tables"] == [{"name": "data", "row_count": 3, "column_count": 4}]
    assert "file_id" not in response.text
    assert client.get("/api/connections", headers=other).json()["connections"] == []
    assert client.get(f"/api/database/schema?connection_id={cid}", headers=other).status_code == 404
    schema = client.get(f"/api/database/schema?connection_id={cid}", headers=headers).json()
    assert schema["dialect"] == "sqlite"
    assert schema["tables"][0]["columns"][0]["type"] == "TEXT"
    def plan(question, schema, **kwargs):
        assert schema["dialect"] == "sqlite"
        return QueryPlan(intent="query", sql="SELECT city, SUM(revenue) AS revenue FROM data GROUP BY city ORDER BY revenue DESC", explanation="Revenue by city", chart="bar")
    monkeypatch.setattr(chat, "generate_plan", plan)
    response = client.post("/api/chat", headers=headers, json={"question": "Revenue by city", "connection_id": cid})
    assert response.status_code == 200, response.text
    assert response.json()["dialect"] == "sqlite"
    assert response.json()["rows"] == [["Mumbai", 80.0], ["Pune", 20.0]]
    assert client.post("/api/chat", headers=other, json={"question":"Revenue", "connection_id":cid}).status_code == 404
    with Session(engine) as session:
        entry = session.get(ConnectionMetadata, cid)
        dataset = open_dataset_engine(entry)
        try:
            schema = describe_schema(dataset)
            result = execute_query(dataset, "SELECT strftime('%Y-%m', order_date), SUM(revenue) FROM data GROUP BY 1 ORDER BY 1", schema, 10, 2)
            assert result["rows"] == [["2025-01",80.0],["2025-02",20.0]]
            assert execute_query(dataset, "SELECT COUNT(*) FROM data", schema, 10, 2)["rows"] == [[3]]
            with pytest.raises(UnsafeQuery):
                execute_query(dataset, "DELETE FROM data", schema, 10, 2)
            with pytest.raises(UnsafeQuery):
                execute_query(dataset, "SELECT * FROM sqlite_master", schema, 10, 2)
            with pytest.raises(UnsafeQuery):
                execute_query(dataset, "SELECT load_extension('evil') FROM data", schema, 10, 2)
            for prohibited in ("DELETE FROM data", "PRAGMA user_version", "SELECT name FROM sqlite_master",
                               "SELECT load_extension('evil') FROM data", "ATTACH DATABASE ':memory:' AS other"):
                with pytest.raises(ExecutionFailed):
                    execute_sqlite(dataset, prohibited, schema, 10, 2)
            raw = dataset.raw_connection()
            try:
                with pytest.raises(sqlite3.OperationalError):
                    raw.driver_connection.execute("DELETE FROM data")
            finally:
                raw.close()
        finally:
            dataset.dispose()


def test_xlsx_multiple_sheets(env):
    client, headers, _, _, _ = env
    workbook = Workbook()
    workbook.active.title = "Sales 2025"
    workbook.active.append(["City", "Amount"])
    workbook.active.append(["Mumbai", 75])
    sheet = workbook.create_sheet("Products")
    sheet.append(["Product", "Price"])
    sheet.append(["Laptop", 50000])
    data = io.BytesIO()
    workbook.save(data)
    response = upload(client, headers, "workbook.xlsx", data.getvalue())
    assert response.status_code == 201, response.text
    assert [t["name"] for t in response.json()["tables"]] == ["sales_2025","products"]


@pytest.mark.parametrize("name,data", [
    ("bad.csv",b"a,b\n1\n"),("empty.csv",b""),("bad.xlsx",b"not zip"),
    ("not_allowed.sqlite",b"database"),("bad.csv",b"a\n\xff"),
    ("large_cell.csv",b"a\n"+b"a"*4001),("header.csv",b"\n")
])
def test_reject_bad_upload(env,name,data):
    client, headers, _, _, path = env
    assert upload(client, headers, name, data).status_code in (413,422)
    assert client.get("/api/connections", headers=headers).json()["connections"] == []
    assert not list(path.rglob("*.sqlite3"))


def test_file_size_limit(env):
    client, headers, _, _, _ = env
    assert upload(client, headers, "large.csv", b"a"*(10*1024*1024+1)).status_code == 413


def test_xlsx_xml_entities_blocked(env):
    client, headers, _, _, _ = env
    content = io.BytesIO()
    with ZipFile(content, "w") as archive:
        archive.writestr("xl/workbook.xml", '<!DOCTYPE x [<!ENTITY x "x">]><x>&x;</x>')
    assert upload(client, headers, "bad.xlsx", content.getvalue()).status_code == 422


def test_import_requires_auth(env):
    client, _, _, _, _ = env
    assert upload(client, {}, "sales.csv", CSV).status_code == 401


def test_native_sqlite_import(env):
    client, headers, other, engine, path = env
    source = path / "source.db"
    with sqlite3.connect(source) as conn:
        conn.executescript("""
        CREATE TABLE customers(id INTEGER PRIMARY KEY, city TEXT);
        CREATE TABLE orders(id INTEGER PRIMARY KEY, customer_id INTEGER REFERENCES customers(id), amount REAL);
        INSERT INTO customers VALUES (1,'Mumbai'),(2,'Pune');
        INSERT INTO orders VALUES (1,1,10),(2,1,25),(3,2,12);
        CREATE VIEW secret_view AS SELECT * FROM customers;
        CREATE TRIGGER ignored_trigger AFTER INSERT ON customers BEGIN SELECT 1; END;
        """)
    res = upload(client, headers, "source.db", source.read_bytes())
    assert res.status_code == 201, res.text
    cid = res.json()["id"]
    assert {t["name"] for t in res.json()["tables"]} == {"customers", "orders"}
    assert client.get(f"/api/database/schema?connection_id={cid}", headers=other).status_code == 404
    with Session(engine) as session:
        dataset = open_dataset_engine(session.get(ConnectionMetadata, cid))
        try:
            schema = describe_schema(dataset)
            result = execute_query(dataset, "SELECT city, SUM(amount) FROM customers JOIN orders ON customers.id=orders.customer_id GROUP BY city ORDER BY city", schema, 10, 2)
            assert result["rows"] == [["Mumbai", 35.0], ["Pune", 12.0]]
            with dataset.connect() as conn:
                assert conn.exec_driver_sql("PRAGMA foreign_key_list(orders)").fetchone()[2] == "customers"
                assert conn.exec_driver_sql("SELECT count(*) FROM sqlite_master WHERE type IN ('view','trigger')").scalar() == 0
        finally:
            dataset.dispose()


def test_native_sqlite_reject_generated_columns(env):
    client, headers, _, _, path = env
    source = path / "generated.db"
    with sqlite3.connect(source) as conn:
        conn.execute("CREATE TABLE unsafe(a INTEGER, b INTEGER GENERATED ALWAYS AS (a + 1))")
    assert upload(client, headers, "generated.db", source.read_bytes()).status_code == 422


def test_native_sqlite_reject_wal(env):
    client, headers, _, _, path = env
    source = path / "wal.db"
    with sqlite3.connect(source) as conn:
        conn.execute("PRAGMA journal_mode=WAL")
        conn.execute("CREATE TABLE sample(id INTEGER)")
    assert upload(client, headers, "wal.db", source.read_bytes()).status_code == 422
