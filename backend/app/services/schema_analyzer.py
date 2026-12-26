from sqlalchemy import inspect
from sqlalchemy.engine import Engine
from app.sql.executor import POSTGRES_READ_CHECK, ensure_postgres_readonly


def describe_schema(engine: Engine) -> dict:
    """Discover only objects in the configured database; never read table rows."""
    with engine.connect() as connection:
        postgres = engine.dialect.name == "postgresql"
        if postgres:
            connection.exec_driver_sql("SET TRANSACTION READ ONLY")
            ensure_postgres_readonly(connection)
        inspector = inspect(connection)
        schema = "public" if postgres else None
        table_names = (connection.exec_driver_sql(POSTGRES_READ_CHECK).scalars().all()
                       if postgres else inspector.get_table_names())
        tables = []
        relationships = []
        for name in sorted(table_names):
            pk = inspector.get_pk_constraint(name, schema=schema).get("constrained_columns") or []
            fks = inspector.get_foreign_keys(name, schema=schema)
            columns = [
                {"name": col["name"], "type": str(col["type"]), "nullable": bool(col["nullable"]),
                 "primary_key": col["name"] in pk}
                for col in inspector.get_columns(name, schema=schema)
            ]
            foreign_keys = [
                {"columns": fk["constrained_columns"], "target_table": fk["referred_table"],
                 "target_schema": fk.get("referred_schema"), "target_columns": fk["referred_columns"]}
                for fk in fks if not postgres or (fk["referred_table"] in table_names and fk.get("referred_schema") in (None, "public"))
            ]
            tables.append({"name": name, "columns": columns, "primary_key": pk, "foreign_keys": foreign_keys})
            relationships.extend({"from_table": name, **fk} for fk in foreign_keys)
        return {"dialect": engine.dialect.name, "database": schema or inspector.default_schema_name, "table_count": len(tables),
                "tables": tables, "relationships": relationships}
