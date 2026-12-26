import os
from pathlib import Path

from dotenv import load_dotenv
from sqlalchemy import create_engine, text
from sqlalchemy.engine import URL
from sqlalchemy.exc import SQLAlchemyError

load_dotenv(Path(__file__).resolve().parent / ".env")


def verify(prefix):
    keys = ("HOST", "PORT", "NAME", "USER", "PASSWORD")
    values = {key: os.getenv(f"{prefix}_DB_{key}") for key in keys}
    if not all(values.values()):
        print(f"{prefix}: missing database configuration")
        return False
    engine = None
    try:
        url = URL.create("mysql+pymysql", username=values["USER"],
                         password=values["PASSWORD"], host=values["HOST"],
                         port=int(values["PORT"]), database=values["NAME"],
                         query={"charset": "utf8mb4"})
        engine = create_engine(url, pool_pre_ping=True,
                               connect_args={"connect_timeout": 10, "read_timeout": 10})
        with engine.connect() as conn:
            print(f"{prefix}: connected to {conn.scalar(text('SELECT DATABASE()'))}")
            if prefix == "BUSINESS":
                print(f"Customers: {conn.scalar(text('SELECT COUNT(*) FROM customers'))}")
        return True
    except (SQLAlchemyError, ValueError) as exc:
        print(f"{prefix}: connection failed ({type(exc).__name__})")
        return False
    finally:
        if engine is not None:
            engine.dispose()


if __name__ == "__main__":
    results = [verify("APP"), verify("BUSINESS")]
    raise SystemExit(0 if all(results) else 1)
