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


def execute_query(engine: Engine, sql: str, schema: dict, max_rows: int, timeout_seconds: int) -> dict:
    query = validate_query(sql, schema, max_rows)
    if not 1 <= timeout_seconds <= 30:
        raise ExecutionFailed("Invalid query timeout")
    start = perf_counter()
    try:
        with engine.connect() as conn:
            ensure_read_only_grants(conn, schema["database"])
            conn.exec_driver_sql("SET SESSION TRANSACTION READ ONLY")
            conn.exec_driver_sql(f"SET SESSION MAX_EXECUTION_TIME = {int(timeout_seconds) * 1000}")
            try:
                result = conn.exec_driver_sql(query)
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
