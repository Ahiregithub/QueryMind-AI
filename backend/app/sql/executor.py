import sqlite3
from datetime import date, datetime, time
from decimal import Decimal
from time import perf_counter

from sqlalchemy.engine import Engine
from sqlalchemy.exc import SQLAlchemyError

from app.sql.validator import validate_query


class ExecutionFailed(Exception):
    pass


class CorrectableQueryError(ExecutionFailed):
    """Only known SQL statement errors may reach the repair loop."""


CORRECTABLE_ERRORS = {1054: "Unknown column", 1052: "Ambiguous column", 1064: "SQL syntax error", 1146: "Table does not exist", 1055: "Invalid grouping"}


def serialize_value(value):
    if value is None or isinstance(value, (bool, int, float)):
        return value
    if isinstance(value, Decimal):
        return str(value)
    if isinstance(value, (datetime, date, time)):
        return value.isoformat()
    if isinstance(value, (bytes, bytearray, memoryview)):
        return "[binary data omitted]"
    return str(value)[:4000]


def ensure_read_only_grants(connection, database: str) -> None:
    """Require the explicit database-scoped SELECT-only grant used by local setup."""
    grants = connection.exec_driver_sql("SHOW GRANTS FOR CURRENT_USER").scalars().all()
    permitted = False
    quoted = database.replace("'", "''").replace(chr(96), chr(96) * 2)
    select_prefix = f"GRANT SELECT ON `{quoted}`.* TO "
    for grant in grants:
        if "WITH GRANT OPTION" in grant.upper():
            raise ExecutionFailed("Business account must not have grant privileges")
        if grant.startswith("GRANT USAGE ON *.* TO "):
            continue
        if grant.startswith(select_prefix):
            permitted = True
            continue
        raise ExecutionFailed("Business account must have only database-scoped SELECT privileges")
    if not permitted:
        raise ExecutionFailed("Business account is missing its read-only grant")


POSTGRES_ROLE_CHECK = """
SELECT NOT (rolsuper OR rolcreatedb OR rolcreaterole OR rolreplication OR rolbypassrls)
       AND NOT has_database_privilege(current_user, current_database(), 'CREATE')
       AND has_schema_privilege(current_user, 'public', 'USAGE')
       AND NOT has_schema_privilege(current_user, 'public', 'CREATE')
FROM pg_catalog.pg_roles WHERE rolname = current_user
"""
POSTGRES_WRITE_CHECK = """
SELECT EXISTS (
    SELECT 1 FROM pg_catalog.pg_class c
    JOIN pg_catalog.pg_namespace n ON n.oid = c.relnamespace
    WHERE n.nspname = 'public' AND c.relkind IN ('r','p','v','m','f')
    AND (has_table_privilege(current_user,c.oid,'INSERT,UPDATE,DELETE,TRUNCATE,REFERENCES,TRIGGER')
         OR has_any_column_privilege(current_user,c.oid,'INSERT,UPDATE,REFERENCES'))
)
"""
POSTGRES_READ_CHECK = """
SELECT c.relname FROM pg_catalog.pg_class c
JOIN pg_catalog.pg_namespace n ON n.oid = c.relnamespace
WHERE n.nspname = 'public' AND c.relkind = 'r'
  AND has_table_privilege(current_user,c.oid,'SELECT')
  AND NOT EXISTS (SELECT 1 FROM pg_catalog.pg_inherits i WHERE i.inhparent = c.oid)
"""


def ensure_postgres_readonly(connection):
    """Reject elevated roles and effective write access in the allowed schema."""
    if connection.exec_driver_sql(POSTGRES_ROLE_CHECK).scalar() is not True:
        raise ExecutionFailed("PostgreSQL account must be a non-admin read-only role without CREATE privileges")
    if connection.exec_driver_sql(POSTGRES_WRITE_CHECK).scalar() is not False:
        raise ExecutionFailed("PostgreSQL account has write privileges in the public schema")
    if not connection.exec_driver_sql(POSTGRES_READ_CHECK).scalars().all():
        raise ExecutionFailed("No eligible readable base tables found in the public schema")


POSTGRES_CORRECTABLE = {"42703": "Unknown column", "42702": "Ambiguous column",
                        "42601": "SQL syntax error", "42P01": "Table does not exist",
                        "42803": "Invalid grouping", "42883": "Unsupported SQL function"}


def execute_postgres(engine, query, max_rows, timeout_seconds):
    start = perf_counter()
    try:
        with engine.connect() as conn:
            # Set before any query on the transaction. Connection close rolls back.
            conn.exec_driver_sql("SET TRANSACTION READ ONLY")
            conn.exec_driver_sql("SET LOCAL search_path TO pg_catalog")
            conn.exec_driver_sql(f"SET LOCAL statement_timeout = {int(timeout_seconds) * 1000}")
            conn.exec_driver_sql(f"SET LOCAL lock_timeout = {min(3000, int(timeout_seconds)*1000)}")
            ensure_postgres_readonly(conn)
            try:
                result = conn.execution_options(stream_results=True, max_row_buffer=100).exec_driver_sql(
                    query, execution_options={"no_parameters": True})
                columns = [str(key) for key in result.keys()]
                rows = []
                estimated_bytes = 0
                capped = False
                for row in result:
                    if perf_counter() - start > timeout_seconds:
                        raise ExecutionFailed("PostgreSQL query timed out")
                    values = [serialize_value(value) for value in row]
                    size = sum(len(str(v).encode("utf-8")) + 8 for v in values)
                    if estimated_bytes + size > 4 * 1024 * 1024:
                        capped = True
                        break
                    rows.append(values)
                    estimated_bytes += size
                    if len(rows) >= max_rows:
                        break
                result.close()
            except SQLAlchemyError as exc:
                category = POSTGRES_CORRECTABLE.get(getattr(getattr(exc, "orig", None), "sqlstate", None))
                if category:
                    raise CorrectableQueryError(category) from None
                raise
        return {"sql": query, "columns": columns, "rows": rows, "row_count": len(rows),
                "duration_ms": round((perf_counter() - start) * 1000),
                "limit_reached": capped or len(rows) >= max_rows}
    except SQLAlchemyError:
        raise ExecutionFailed("PostgreSQL query failed or timed out.") from None


def execute_query(engine: Engine, sql: str, schema: dict, max_rows: int, timeout_seconds: int) -> dict:
    query = validate_query(sql, schema, max_rows)
    if not 1 <= timeout_seconds <= 30:
        raise ExecutionFailed("Invalid query timeout")
    if schema.get("dialect") == "sqlite":
        return execute_sqlite(engine, query, schema, max_rows, timeout_seconds)
    if schema.get("dialect") == "postgresql":
        return execute_postgres(engine, query, max_rows, timeout_seconds)
    start = perf_counter()
    try:
        with engine.connect() as conn:
            ensure_read_only_grants(conn, schema["database"])
            conn.exec_driver_sql("SET SESSION TRANSACTION READ ONLY")
            conn.exec_driver_sql(f"SET SESSION MAX_EXECUTION_TIME = {int(timeout_seconds) * 1000}")
            try:
                # The validated statement has no bound parameters. Passing an
                # empty dict to a pyformat driver still interpolates percent
                # signs (DATE_FORMAT, LIKE, modulo), so use its no-args path.
                result = conn.exec_driver_sql(query, execution_options={"no_parameters": True})
            except SQLAlchemyError as exc:
                args = getattr(getattr(exc, "orig", None), "args", ())
                category = CORRECTABLE_ERRORS.get(args[0]) if args and isinstance(args[0], int) else None
                if category:
                    raise CorrectableQueryError(category) from None
                raise
            columns = [str(key) for key in result.keys()]
            rows = [[serialize_value(value) for value in row] for row in result.fetchmany(max_rows)]
        return {"sql": query, "columns": columns, "rows": rows, "row_count": len(rows),
                "duration_ms": round((perf_counter() - start) * 1000),
                "limit_reached": len(rows) >= max_rows}
    except SQLAlchemyError:
        raise ExecutionFailed("Query execution failed or timed out. Try rephrasing your question.") from None


SQLITE_FUNCTIONS = frozenset("""
count sum avg min max round abs ceil ceiling floor mod pow power sqrt
coalesce nullif if iif lower upper concat concat_ws length substr substring
trim ltrim rtrim replace date time datetime strftime julianday unixepoch
row_number rank dense_rank lag lead first_value last_value group_concat
typeof printf format instr sign total
""".split())


def execute_sqlite(engine, query, schema, max_rows, timeout_seconds):
    """Defense in depth: immutable file, authorizer, and SQLite VM deadline."""
    start = perf_counter()
    deadline = start + timeout_seconds
    table_names = {t["name"] for t in schema["tables"]}

    def authorize(action, obj, arg, database, source):
        if action == sqlite3.SQLITE_SELECT:
            return sqlite3.SQLITE_OK
        # SQLite reports database=None and column="" for COUNT(*) table reads.
        if action == sqlite3.SQLITE_READ and obj in table_names and (
                database == "main" or (database is None and arg == "")):
            return sqlite3.SQLITE_OK
        if action == sqlite3.SQLITE_FUNCTION and (arg or "").lower() in SQLITE_FUNCTIONS:
            return sqlite3.SQLITE_OK
        return sqlite3.SQLITE_DENY

    connection = None
    try:
        connection = engine.raw_connection()
        driver = connection.driver_connection
        driver.set_authorizer(authorize)
        driver.set_progress_handler(lambda: int(perf_counter() >= deadline), 1000)
        cursor = driver.execute(query)
        columns = [col[0] for col in cursor.description]
        rows = []
        output_bytes = 0
        byte_cap_reached = False
        for row in cursor:
            serialized = [serialize_value(v) for v in row]
            # Approximate payload cap in addition to the row limit.
            size = sum(len(str(v).encode("utf-8")) + 8 for v in serialized)
            if output_bytes + size > 4 * 1024 * 1024:
                byte_cap_reached = True
                break
            rows.append(serialized)
            output_bytes += size
            if len(rows) >= max_rows:
                break
        cursor.close()
        return {"sql": query, "columns": columns, "rows": rows, "row_count": len(rows),
                "duration_ms": round((perf_counter() - start) * 1000),
                "limit_reached": len(rows) >= max_rows or byte_cap_reached}
    except sqlite3.Error as exc:
        message = str(exc).lower()
        categories = {"no such column": "Unknown column", "ambiguous column name": "Ambiguous column",
                      "no such table": "Table does not exist", "syntax error": "SQL syntax error",
                      "no such function": "Unsupported SQL function"}
        for prefix, category in categories.items():
            if prefix in message and getattr(exc, "sqlite_errorcode", None) == sqlite3.SQLITE_ERROR:
                raise CorrectableQueryError(category) from None
        raise ExecutionFailed("SQLite query was blocked, failed or timed out.") from None
    except SQLAlchemyError:
        raise ExecutionFailed("SQLite query could not be executed.") from None
    finally:
        if connection is not None:
            connection.driver_connection.set_progress_handler(None, 0)
            connection.driver_connection.set_authorizer(None)
            connection.close()
