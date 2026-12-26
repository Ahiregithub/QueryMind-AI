from app.services.schema_retrieval import json_size, retrieve_schema
from app.nlp.processor import process_question
from app.routers import chat
from app.schemas.chat import QueryPlan
from app.sql.executor import CorrectableQueryError
from fastapi import HTTPException
import pytest


def table(name, *cols):
    return {"name": name, "columns": [{"name": c, "type": "TEXT"} for c in cols],
            "primary_key": [cols[0]], "foreign_keys": []}


@pytest.fixture
def schema():
    tables = [table("customers", "customer_id", "city"), table("orders", "order_id", "customer_id"),
              table("order_items", "order_id", "product_id", "unit_price", "quantity"),
              table("products", "product_id", "product_name", "category")]
    tables += [table(f"archive_{i}", "id", "created_at", "description") for i in range(45)]
    relationships = []
    for a, b, column in [("orders", "customers", "customer_id"), ("order_items", "orders", "order_id"),
                         ("order_items", "products", "product_id")]:
        edge = {"columns": [column], "target_table": b, "target_columns": [column], "target_schema": None}
        next(t for t in tables if t["name"] == a)["foreign_keys"].append(edge)
        relationships.append({"from_table": a, **edge})
    return {"database": "sales", "dialect": "mysql", "tables": tables,
            "table_count": len(tables), "relationships": relationships}


def test_small_schema_passthrough(schema):
    schema["tables"] = schema["tables"][:4]
    r = retrieve_schema(schema, "Anything")
    assert not r.partial
    assert r.total_tables == 4
    assert len(r.schema["relationships"]) == 3


def test_join_bridge_and_budget(schema):
    r = retrieve_schema(schema, "Customers by product category", max_tables=5, max_bytes=8000)
    assert set(r.selected_tables) == {"customers", "orders", "order_items", "products"}
    assert r.partial and r.total_tables == 49
    assert r.bytes_used == json_size(r.schema) <= 8000
    assert len(r.schema["relationships"]) == 3
    assert "archive_" not in str(r.schema)


def test_hinglish_retrieval(schema):
    r = retrieve_schema(schema, "Mumbai ke grahak kitne hain?")
    assert r.selected_tables[0] == "customers"
    assert len(r.selected_tables) <= 12


def test_contextual_followup(schema):
    history = [{"role": "user", "question": "Show customers by city"},
               {"role": "assistant", "sql": "SELECT city, COUNT(*) FROM customers GROUP BY city", "row_count": 3}]
    r = retrieve_schema(schema, "What about Mumbai?", history)
    assert "customers" in r.selected_tables
    assert "orders" in r.selected_tables
    # New request only builds an index from the new authorized schema.
    different = {"database": "another", "tables": [table(f"misc_{i}", "value") for i in range(20)]}
    result = retrieve_schema(different, "What about Mumbai?", history)
    assert not result.selected_tables


def test_no_relevance_and_wide_table(schema):
    assert retrieve_schema(schema, "zzzzzz unknown topic").selected_tables == ()
    wide = {"database": "sales", "tables": [table("wide", *["column_" + str(i)*20 for i in range(120)])]}
    r = retrieve_schema(wide, "wide", max_bytes=2048)
    assert not r.selected_tables
    assert r.bytes_used <= 2048


def test_exact_current_question_beats_old_context(schema):
    history = [{"role": "assistant", "sql": "SELECT * FROM archive_1"}]
    r = retrieve_schema(schema, "Product category", history)
    assert r.selected_tables[0] == "products"


def test_chat_retrieval_and_full_validation(schema, monkeypatch):
    calls = []
    def plan(question, selected, **kwargs):
        calls.append(selected)
        return QueryPlan(intent="query", sql="SELECT city FROM customers", explanation="Cities")
    def execute(engine, sql, full, *_):
        assert full is schema
        assert len(full["tables"]) == 49
        return {"sql":sql,"columns":["city"],"rows":[["Mumbai"]],"row_count":1,"duration_ms":1,"limit_reached":False}
    monkeypatch.setattr(chat, "generate_plan", plan)
    monkeypatch.setattr(chat, "execute_query", execute)
    response = chat.execute_turn(process_question("Show customer cities"), schema, object(), [], 1, None)
    assert response.rows == [["Mumbai"]]
    assert response.schema_retrieval.partial
    assert len(calls[0]["tables"]) < 49
    assert "customers" in response.schema_retrieval.selected_tables


def test_omitted_table_and_no_match(schema, monkeypatch):
    def plan(*args, **kwargs):
        return QueryPlan(intent="query", sql="SELECT * FROM archive_20", explanation="Archive")
    def never(*args, **kwargs):
        pytest.fail("Unretrieved table must not execute")
    monkeypatch.setattr(chat, "generate_plan", plan)
    monkeypatch.setattr(chat, "execute_query", never)
    with pytest.raises(HTTPException) as exc:
        chat.execute_turn(process_question("Show customers"), schema, object(), [], 1, None)
    assert exc.value.status_code == 422
    monkeypatch.setattr(chat, "generate_plan", never)
    result = chat.execute_turn(process_question("zzzzzz"), schema, object(), [], 1, None)
    assert result.intent == "clarify"
    assert result.schema_retrieval.selected_tables == []


def test_retrieval_used_during_correction(schema, monkeypatch):
    calls = []
    attempts = []
    def plan(question, selected, **kwargs):
        calls.append((selected, kwargs["correction"]))
        return QueryPlan(intent="query", sql="SELECT city FROM customers", explanation="Cities")
    def execute(engine, sql, full, *_):
        attempts.append(sql)
        assert full is schema
        if len(attempts) == 1:
            raise CorrectableQueryError("Unknown column")
        return {"sql":sql,"columns":["city"],"rows":[["Mumbai"]],"row_count":1,"duration_ms":1,"limit_reached":False}
    monkeypatch.setattr(chat, "generate_plan", plan)
    monkeypatch.setattr(chat, "execute_query", execute)
    result = chat.execute_turn(process_question("Show customers"), schema, object(), [], 1, None)
    assert result.correction_attempts == 1
    assert len(calls) == 2
    assert calls[1][1]["error_category"] == "Unknown column"
    assert "customers" in [t["name"] for t in calls[1][0]["tables"]]


def test_exact_identifier_with_digits(schema):
    r = retrieve_schema(schema, "Show archive_20", max_tables=3)
    assert r.selected_tables[0] == "archive_20"


def test_real_sqlite_retrieval_and_join(monkeypatch):
    from sqlalchemy import create_engine
    from app.services.schema_analyzer import describe_schema
    engine = create_engine("sqlite://")
    with engine.begin() as conn:
        conn.exec_driver_sql("CREATE TABLE customers(id INTEGER PRIMARY KEY, city TEXT)")
        conn.exec_driver_sql("CREATE TABLE orders(id INTEGER PRIMARY KEY, customer_id INTEGER REFERENCES customers(id), amount REAL)")
        conn.exec_driver_sql("INSERT INTO customers VALUES(1,'Mumbai'),(2,'Pune')")
        conn.exec_driver_sql("INSERT INTO orders VALUES(1,1,30),(2,1,20),(3,2,10)")
        for i in range(20):
            conn.exec_driver_sql(f"CREATE TABLE archive_{i}(id INTEGER)")
    schema = describe_schema(engine)
    def plan(question, context, **kwargs):
        assert {t["name"] for t in context["tables"]} == {"customers", "orders"}
        return QueryPlan(intent="query", sql="SELECT city, SUM(amount) FROM customers JOIN orders ON customers.id=orders.customer_id GROUP BY city ORDER BY city", explanation="Sales by city")
    monkeypatch.setattr(chat, "generate_plan", plan)
    try:
        res = chat.execute_turn(process_question("Show order amount by customer city"), schema, engine, [], 1, None)
        assert res.rows == [["Mumbai", 50.0], ["Pune", 10.0]]
        assert res.schema_retrieval.total_tables == 22
    finally:
        engine.dispose()
