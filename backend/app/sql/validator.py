"""Fail-closed SELECT validation for supported business database dialects."""
import re

import sqlglot
from sqlglot import exp, ErrorLevel
from sqlglot.errors import SqlglotError
from sqlglot.optimizer.scope import Scope, traverse_scope


class UnsafeQuery(ValueError):
    pass


# Only known analytical functions; all unknown/UDF/side-effect functions are rejected.
FUNCTIONS = frozenset("""
COUNT SUM AVG MIN MAX ROUND ABS CEIL CEILING FLOOR MOD POWER SQRT
COALESCE NULLIF IF CASE CAST TRY_CAST LOWER UPPER CONCAT CONCAT_WS LENGTH
CHAR_LENGTH SUBSTRING TRIM LTRIM RTRIM REPLACE LEFT RIGHT
DATE YEAR MONTH DAY DAYOFMONTH WEEK QUARTER CURRENT_DATE CURRENT_TIMESTAMP
EXTRACT TIME_TO_STR TS_OR_DS_TO_TIMESTAMP DATE_ADD DATE_SUB DATE_DIFF
DATEDIFF TIMESTAMP_DIFF TIMESTAMP_TRUNC DATE_TRUNC DAY_OF_WEEK
ROW_NUMBER RANK DENSE_RANK LAG LEAD FIRST_VALUE LAST_VALUE
GREATEST LEAST GROUP_CONCAT STR_TO_DATE
""".split())
BLOCKED = frozenset("""
Insert Update Delete Drop Alter Create Merge TruncateTable Command Execute
Into Lock Parameter SessionParameter Placeholder Var PropertyEQ Set SetItem
Transaction Commit Rollback Grant Revoke Copy LoadData Use Attach Detach
Hint QueryOption Unnest Lateral TableFromRows TableSample MatchRecognize
""".split())


def validate_query(raw_sql: str, schema: dict, max_rows: int = 500) -> str:
    if not isinstance(raw_sql, str) or not raw_sql.strip() or len(raw_sql) > 12000:
        raise UnsafeQuery("SQL is empty or too large")
    if re.search(r"/\*|--|#", raw_sql):
        raise UnsafeQuery("SQL comments and optimizer hints are not allowed")
    if not 1 <= max_rows <= 1000:
        raise UnsafeQuery("Invalid result limit")
    dialect = schema.get("dialect", "mysql")
    if dialect not in {"mysql", "sqlite", "postgresql"}:
        raise UnsafeQuery("Unsupported database dialect")
    names = {t["name"] for t in schema.get("tables", [])}
    database = schema.get("database")
    if dialect == "postgresql" and database != "public":
        raise UnsafeQuery("PostgreSQL is restricted to the public schema")
    try:
        sql_dialect = "postgres" if dialect == "postgresql" else dialect
        statements = sqlglot.parse(raw_sql, read=sql_dialect)
        if len(statements) != 1 or not isinstance(statements[0], (exp.Select, exp.SetOperation)):
            raise UnsafeQuery("Only a single read-only SELECT is permitted")
        tree = statements[0]
        found_table = False
        for node in tree.walk():
            if type(node).__name__ in BLOCKED:
                date_unit = (
                    dialect == "postgresql" and isinstance(node, exp.Var)
                    and type(node.parent).__name__ in {"TimestampTrunc", "DateTrunc", "Extract"}
                    and node.arg_key in {"unit", "this"}
                    and node.name.upper() in {"YEAR", "QUARTER", "MONTH", "WEEK", "DAY", "HOUR", "MINUTE", "SECOND", "DOW", "DOY"}
                )
                if not date_unit:
                    raise UnsafeQuery("SQL contains a prohibited operation")
            if isinstance(node, exp.With) and node.args.get("recursive"):
                raise UnsafeQuery("Recursive CTEs are not permitted")
            if dialect == "postgresql":
                if isinstance(node, exp.Dot) or type(node).__name__ in {"Operator", "UserDefinedFunction", "Collate"}:
                    raise UnsafeQuery("Qualified functions and custom operators are not permitted")
                if isinstance(node, exp.DataType) and getattr(node.this, "name", "") not in {
                    "INT", "BIGINT", "SMALLINT", "FLOAT", "DOUBLE", "DECIMAL", "TEXT", "VARCHAR",
                    "CHAR", "DATE", "TIMESTAMP", "TIMESTAMPTZ", "BOOLEAN", "TIME", "TIMETZ"
                }:
                    raise UnsafeQuery("Unsupported PostgreSQL cast type")
            if isinstance(node, exp.Func):
                if isinstance(node, exp.Anonymous) or node.sql_name() not in FUNCTIONS:
                    raise UnsafeQuery("SQL contains a function outside the analytical allowlist")
        for scope in traverse_scope(tree):
            for _, source in scope.selected_sources.values():
                if isinstance(source, exp.Table):
                    if not isinstance(source.this, exp.Identifier):
                        raise UnsafeQuery("Table-valued functions are not permitted")
                    if source.catalog or (source.db and source.db != database):
                        raise UnsafeQuery("Cross-database access is not permitted")
                    if source.name not in names:
                        raise UnsafeQuery("SQL references an unknown or unauthorized table")
                    if dialect == "postgresql":
                        # Qualify base tables, not CTE aliases. Do not allow search_path shadowing.
                        source.set("db", exp.to_identifier("public", quoted=True))
                        source.set("this", exp.to_identifier(source.name, quoted=True))
                    found_table = True
                elif not isinstance(source, Scope):
                    raise UnsafeQuery("Unsupported query source")
        if not found_table:
            raise UnsafeQuery("Query must reference an authorized business table")
        limit = tree.args.get("limit")
        if limit is not None:
            value = limit.expression
            if not isinstance(value, exp.Literal) or not value.is_int or int(value.this) < 0:
                raise UnsafeQuery("LIMIT must be a nonnegative integer")
            max_rows = min(max_rows, int(value.this))
        offset = tree.args.get("offset")
        if offset:
            value = offset.expression
            if not isinstance(value, exp.Literal) or not value.is_int or not 0 <= int(value.this) <= 100000:
                raise UnsafeQuery("Unsupported or excessive OFFSET")
        return tree.limit(max_rows).sql(dialect=sql_dialect, unsupported_level=ErrorLevel.RAISE)
    except SqlglotError:
        raise UnsafeQuery("SQL could not be safely parsed") from None
