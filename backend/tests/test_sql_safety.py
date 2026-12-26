import pytest
from unittest.mock import MagicMock
from decimal import Decimal

from app.sql.validator import UnsafeQuery, validate_query
from app.sql.executor import execute_query, ExecutionFailed, ensure_read_only_grants, serialize_value
from app.nlp.processor import process_question

SCHEMA = {"database": "querymind_sales", "tables": [{"name": name} for name in ("customers", "orders", "order_items", "products")]}


@pytest.mark.parametrize("query", [
    "SELECT customer_name FROM customers",
    "SELECT city, COUNT(*) FROM customers GROUP BY city HAVING COUNT(*) > 1",
    "SELECT DATE_FORMAT(order_date, '%Y-%m'), SUM(quantity*unit_price) FROM orders JOIN order_items USING(order_id) GROUP BY 1",
    "WITH recent AS (SELECT * FROM orders WHERE status = 'Completed') SELECT COUNT(*) FROM recent",
    "SELECT customer_id FROM customers WHERE customer_id IN (SELECT customer_id FROM orders)",
    "SELECT customer_id FROM customers UNION SELECT customer_id FROM orders",
])
def test_read_queries(query):
    assert "LIMIT 500" in validate_query(query, SCHEMA)


@pytest.mark.parametrize("query", [
    "DELETE FROM customers", "INSERT INTO customers VALUES (1, 'X', 'Y', '2025-01-01')",
    "UPDATE customers SET city='X'", "DROP TABLE orders", "ALTER TABLE orders DROP COLUMN status",
    "SELECT * FROM customers; DELETE FROM orders",
    "SELECT * FROM mysql.user", "SELECT * FROM information_schema.tables",
    "SELECT * FROM querymind_app.users", "SELECT * FROM missing_table",
    "SELECT * FROM customers FOR UPDATE", "SELECT * FROM customers LOCK IN SHARE MODE",
    "SELECT SLEEP(1) FROM customers", "SELECT BENCHMARK(1000000, MD5('x')) FROM customers",
    "SELECT LOAD_FILE('/etc/passwd') FROM customers", "SELECT GET_LOCK('x', 1) FROM customers",
    "SELECT * FROM customers INTO OUTFILE '/tmp/out'",
    "SELECT @x := customer_id FROM customers", "SELECT @@version FROM customers",
    "SELECT /*+ MAX_EXECUTION_TIME(0) */ * FROM customers",
    "SELECT * FROM customers /*!50000 UNION SELECT * FROM mysql.user */",
    "WITH x AS (SELECT * FROM mysql.user) SELECT * FROM x",
    "SELECT * FROM customers LIMIT 1 OFFSET 1000000",
    "SELECT 1",
])
def test_unsafe_queries(query):
    with pytest.raises(UnsafeQuery):
        validate_query(query, SCHEMA)


def test_result_cap():
    assert validate_query("SELECT * FROM customers LIMIT 10000000", SCHEMA).endswith("LIMIT 500")
    assert validate_query("SELECT * FROM customers LIMIT 5", SCHEMA).endswith("LIMIT 5")


def mock_engine(grants):
    conn = MagicMock()
    grant_result = MagicMock()
    grant_result.scalars.return_value.all.return_value = grants
    data_result = MagicMock()
    data_result.keys.return_value = ["revenue"]
    data_result.fetchmany.return_value = [(Decimal("30.50"),)]
    def execute(sql, **kwargs):
        if sql == "SHOW GRANTS FOR CURRENT_USER":
            return grant_result
        if sql.startswith("SELECT"):
            return data_result
        return MagicMock()
    conn.exec_driver_sql.side_effect = execute
    engine = MagicMock()
    engine.connect.return_value.__enter__.return_value = conn
    return engine, conn

READ_GRANTS = ["GRANT USAGE ON *.* TO `querymind_reader`@`localhost`",
               "GRANT SELECT ON `querymind_sales`.* TO `querymind_reader`@`localhost`"]


def test_execution_limits_and_decimal():
    engine, connection = mock_engine(READ_GRANTS)
    result = execute_query(engine, "SELECT SUM(unit_price) AS revenue FROM products", SCHEMA, 20, 10)
    assert result["rows"] == [["30.50"]]
    assert result["sql"].endswith("LIMIT 20")
    calls = [call.args[0] for call in connection.exec_driver_sql.call_args_list]
    assert calls[1:3] == ["SET SESSION TRANSACTION READ ONLY", "SET SESSION MAX_EXECUTION_TIME = 10000"]
    assert calls[-1].endswith("LIMIT 20")


def test_reject_overprivileged_account():
    engine, conn = mock_engine(READ_GRANTS + ["GRANT UPDATE ON `querymind_sales`.* TO `querymind_reader`@`localhost`"])
    with pytest.raises(ExecutionFailed):
        execute_query(engine, "SELECT * FROM customers", SCHEMA, 20, 10)
    assert conn.exec_driver_sql.call_count == 1


def test_hinglish_intent():
    assert process_question("Mumbai se kitne customers hain?").aggregation_hint == "count"
    assert process_question("Show monthly sales trends").chart_hint == "line"


@pytest.mark.parametrize("code,expected", [(1054, True), (1064, True), (1142, False), (3024, False)])
def test_only_safe_statement_errors_are_correctable(code, expected):
    from sqlalchemy.exc import OperationalError
    from app.sql.executor import CorrectableQueryError
    engine, connection = mock_engine(READ_GRANTS)
    original = connection.exec_driver_sql.side_effect
    def execute(sql, **kwargs):
        if sql.startswith("SELECT"):
            raise OperationalError(sql, None, Exception(code, "private database error"))
        return original(sql, **kwargs)
    connection.exec_driver_sql.side_effect = execute
    with pytest.raises(ExecutionFailed) as error:
        execute_query(engine, "SELECT * FROM customers", SCHEMA, 20, 10)
    assert isinstance(error.value, CorrectableQueryError) is expected
    assert "private database error" not in str(error.value)


@pytest.mark.parametrize("sql", [
    "SELECT DATE_FORMAT(order_date, '%Y-%m') AS month, COUNT(*) AS total FROM orders GROUP BY 1",
    "SELECT customer_name FROM customers WHERE city LIKE 'Mum%'",
    "SELECT customer_id % 2 AS remainder FROM customers",
])
def test_pymysql_literal_percent_no_parameter_interpolation(sql):
    from pymysql.cursors import Cursor
    from sqlalchemy.dialects.mysql.pymysql import MySQLDialect_pymysql

    engine, connection = mock_engine(READ_GRANTS)
    original = connection.exec_driver_sql.side_effect
    cursor = Cursor(MagicMock())
    captured = []
    # The real SQLAlchemy MySQL dialect's no-parameter DBAPI call invokes
    # cursor.execute(statement) with no second arg. Exercise the real
    # PyMySQL mogrify logic without any network database.
    def driver_execute(statement, args=None):
        captured.append(cursor.mogrify(statement, args))
    dbapi = MagicMock()
    dbapi.execute.side_effect = driver_execute
    dialect = MySQLDialect_pymysql()
    def execute(statement, **kwargs):
        if statement.startswith("SELECT"):
            assert kwargs["execution_options"] == {"no_parameters": True}
            dialect.do_execute_no_params(dbapi, statement)
        return original(statement, **kwargs)
    connection.exec_driver_sql.side_effect = execute
    result = execute_query(engine, sql, SCHEMA, 20, 10)
    assert captured == [result["sql"]]
    dbapi.execute.assert_called_once_with(result["sql"])
