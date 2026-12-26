"""Live, read-only checks against the initialized Docker demo database."""
from app.database.connection import app_engine, business_engine
from app.services.schema_analyzer import describe_schema
from app.sql.executor import execute_query

def main():
    with app_engine().connect() as connection:
        for table in ("users", "conversations", "messages", "query_history", "connection_metadata"):
            connection.exec_driver_sql(f"SELECT 1 FROM {table} LIMIT 1")
    print("Application tables: OK")
    engine = business_engine()
    schema = describe_schema(engine)
    expected = {"customers", "orders", "products", "order_items"}
    assert expected.issubset({table["name"] for table in schema["tables"]}), "Missing demo tables"
    result = execute_query(engine, "SELECT COUNT(*) AS total FROM customers", schema, 100, 10)
    assert result["rows"] == [[8]], "Unexpected demo customer count"
    print("Business data and SELECT-only account: OK (8 customers)")
    trend = execute_query(engine, "SELECT DATE_FORMAT(order_date, '%Y-%m') AS month, COUNT(*) AS total FROM orders GROUP BY 1 ORDER BY 1", schema, 100, 10)
    assert len(trend["rows"]) == 3, "Unexpected demo monthly trend"
    print("Validated analytical SQL: OK (3 months)")


if __name__ == "__main__":
    main()
