"""Configure the local .env without exposing passwords or overwriting existing secrets."""
from getpass import getpass
from pathlib import Path
import secrets
import shutil

from dotenv import dotenv_values, set_key

base = Path(__file__).resolve().parent
env = base / ".env"
if not env.exists():
    shutil.copyfile(base / ".env.example", env)

values = dotenv_values(env)
for key, prompt in (
    ("APP_DB_PASSWORD", "Password for querymind_app_user: "),
    ("BUSINESS_DB_PASSWORD", "Password for querymind_reader: "),
):
    if not values.get(key):
        while True:
            password = getpass(prompt)
            if password:
                set_key(str(env), key, password)
                break
            print("Password cannot be empty.")

if not values.get("JWT_SECRET"):
    set_key(str(env), "JWT_SECRET", secrets.token_urlsafe(48))
    print("Generated a local authentication secret.")

print("Local .env configured. Do not commit or share this file.")
