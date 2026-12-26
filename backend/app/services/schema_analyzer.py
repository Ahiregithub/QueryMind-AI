from sqlalchemy import inspect
from sqlalchemy.engine import Engine


def describe_schema(engine: Engine) -> dict:
    """Discover only objects in the configured database; never read table rows."""
    with engine.connect() as connection:
        inspector = inspect(connection)
        tables = []
        relationships = []
        for name in sorted(inspector.get_table_names()):
            pk = inspector.get_pk_constraint(name).get("constrained_columns") or []
            fks = inspector.get_foreign_keys(name)
            columns = [
                {"name": col["name"], "type": str(col["type"]), "nullable": bool(col["nullable"]),
                 "primary_key": col["name"] in pk}
                for col in inspector.get_columns(name)
            ]
            foreign_keys = [
                {"columns": fk["constrained_columns"], "target_table": fk["referred_table"],
                 "target_schema": fk.get("referred_schema"), "target_columns": fk["referred_columns"]}
                for fk in fks
            ]
            tables.append({"name": name, "columns": columns, "primary_key": pk, "foreign_keys": foreign_keys})
            relationships.extend({"from_table": name, **fk} for fk in foreign_keys)
        return {"dialect": engine.dialect.name, "database": inspector.default_schema_name, "table_count": len(tables),
                "tables": tables, "relationships": relationships}
