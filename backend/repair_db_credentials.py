"""Repair only the two local development accounts; never print or store root password."""
from getpass import getpass
from pathlib import Path
import secrets
import shutil

import pymysql
from dotenv import dotenv_values, set_key

BASE = Path(__file__).resolve().parent
ENV = BASE / ".env"
if not ENV.exists():
    shutil.copyfile(BASE / ".env.example", ENV)

config = dotenv_values(ENV)
accounts = (
    ("APP", "querymind_app_user", "querymind_app"),
    ("BUSINESS", "querymind_reader", "querymind_sales"),
)
for prefix, user, database in accounts:
    if (config.get(f"{prefix}_DB_HOST") != "127.0.0.1"
        or config.get(f"{prefix}_DB_PORT") != "3306"
        or config.get(f"{prefix}_DB_USER") != user
        or config.get(f"{prefix}_DB_NAME") != database):
        raise SystemExit("Unexpected database configuration. This utility is only for the default local development setup.")

print("This will rotate passwords for the two QueryMind development accounts.")
print("The new passwords will be saved only in backend/.env.")
if input("Continue? [y/N]: ").strip().lower() != "y":
    raise SystemExit("Cancelled")

try:
    root = pymysql.connect(host="127.0.0.1", port=3306, user="root",
                           password=getpass("Enter your MySQL ROOT password: "),
                           connect_timeout=5, autocommit=True)
except pymysql.MySQLError as exc:
    raise SystemExit(f"Root connection failed (MySQL error {exc.args[0]}).")

try:
    with root.cursor() as cursor:
        for prefix, user, database in accounts:
            password = "Qm9!" + secrets.token_urlsafe(32)
            # MySQL accounts are fixed above; passwords are passed as parameter values.
            cursor.execute(
                f"ALTER USER '{user}'@'localhost' IDENTIFIED BY %s", (password,)
            )
            set_key(str(ENV), f"{prefix}_DB_PASSWORD", password)
            print(f"{prefix}: password rotated and local configuration updated.")
    if not config.get("JWT_SECRET"):
        set_key(str(ENV), "JWT_SECRET", secrets.token_urlsafe(48))
except pymysql.MySQLError as exc:
    raise SystemExit(f"Account repair stopped (MySQL error {exc.args[0]}).")
finally:
    root.close()

print("Done. Run: python verify_db.py")
