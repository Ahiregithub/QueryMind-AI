"""Create a small fictional SQLite database to verify native file import."""
import sqlite3
from pathlib import Path

path = Path(__file__).with_name("demo_dataset.db")
try:
    with path.open("xb"):
        pass
except FileExistsError:
    raise SystemExit(f"{path.name} already exists. Upload the existing file or rename it first.")

try:
    with sqlite3.connect(path) as conn:
        conn.executescript("""
        CREATE TABLE customers(id INTEGER PRIMARY KEY, name TEXT, city TEXT);
        CREATE TABLE orders(id INTEGER PRIMARY KEY, customer_id INTEGER REFERENCES customers(id),
                            order_date TEXT, amount REAL);
        INSERT INTO customers VALUES (1,'Asha','Mumbai'),(2,'Dev','Pune'),(3,'Ira','Mumbai');
        INSERT INTO orders VALUES (1,1,'2025-01-10',2500),(2,1,'2025-02-10',1000),
                                  (3,2,'2025-02-15',1750),(4,3,'2025-03-20',900);
        """)
except Exception:
    path.unlink(missing_ok=True)
    raise
print(f"Created {path}. Upload it in QueryMind AI > Connections.")
