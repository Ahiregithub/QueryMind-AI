from unittest.mock import MagicMock

import pytest

from app.sql.executor import (POSTGRES_ROLE_CHECK, POSTGRES_READ_CHECK,
                              POSTGRES_WRITE_CHECK, ExecutionFailed, execute_query)
from app.sql.validator import UnsafeQuery, validate_query

SCHEMA = {"dialect": "postgresql", "database": "public", "tables": [{"name": "orders"}]}


def test_postgres_analytical_query():
    sql = validate_query("SELECT DATE_TRUNC('month', order_date), SUM(amount) FROM orders GROUP BY 1", SCHEMA, 20)
    assert '"public"."orders"' in sql
    assert "LIMIT 20" in sql
    assert "DATE_TRUNC" in sql
    sql = validate_query("WITH totals AS (SELECT SUM(amount) AS amount FROM orders) SELECT amount FROM totals", SCHEMA)
    assert '"public"."orders"' in sql


@pytest.mark.parametrize("sql", [
    "SELECT * FROM pg_catalog.pg_roles",
    "SELECT pg_sleep(1) FROM orders",
    "SELECT public.abs(amount) FROM orders",
    "SELECT amount OPERATOR(public.+) amount FROM orders",
    "SELECT amount::custom_type FROM orders",
    "WITH x AS (DELETE FROM orders RETURNING *) SELECT * FROM x",
    "SELECT * FROM orders FOR UPDATE",
    "SELECT * FROM orders; DELETE FROM orders",
    "SELECT * FROM unknown",
])
def test_postgres_unsafe_queries(sql):
    with pytest.raises(UnsafeQuery):
        validate_query(sql, SCHEMA)


def mock_engine(writable=False):
    engine = MagicMock()
    conn = engine.connect.return_value.__enter__.return_value
    result = MagicMock()
    result.keys.return_value = ["total"]
    result.__iter__.return_value = iter([(7,)])
    conn.execution_options.return_value = conn

    def execute(sql, **kwargs):
        response = MagicMock()
        if sql == POSTGRES_ROLE_CHECK:
            response.scalar.return_value = True
        elif sql == POSTGRES_WRITE_CHECK:
            response.scalar.return_value = writable
        elif sql == POSTGRES_READ_CHECK:
            response.scalars.return_value.all.return_value = ["orders"]
        elif sql.startswith("SELECT COUNT"):
            return result
        return response

    conn.exec_driver_sql.side_effect = execute
    return engine, conn


def test_postgres_execution_readonly():
    engine, conn = mock_engine()
    result = execute_query(engine, "SELECT COUNT(*) FROM orders", SCHEMA, 20, 3)
    assert result["rows"] == [[7]]
    calls = [call.args[0] for call in conn.exec_driver_sql.call_args_list]
    assert calls[0] == "SET TRANSACTION READ ONLY"
    assert "SET LOCAL search_path TO pg_catalog" in calls
    assert "SET LOCAL statement_timeout = 3000" in calls
    assert '"public"."orders"' in calls[-1]
    assert conn.exec_driver_sql.call_args.kwargs == {"execution_options": {"no_parameters": True}}


def test_postgres_writable_account_rejected():
    engine, conn = mock_engine(writable=True)
    with pytest.raises(ExecutionFailed, match="write privileges"):
        execute_query(engine, "SELECT COUNT(*) FROM orders", SCHEMA, 20, 3)
    assert not conn.execution_options.called
