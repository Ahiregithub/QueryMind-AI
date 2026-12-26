"""Initialize an independent, persistent encryption key without printing secrets."""
from pathlib import Path
from cryptography.fernet import Fernet
from dotenv import dotenv_values, set_key

env = Path(__file__).resolve().parent / ".env"
if not env.is_file():
    raise SystemExit("Create backend/.env using your existing setup before running this command.")
key = dotenv_values(env).get("CONNECTION_ENCRYPTION_KEY")
if key:
    try:
        Fernet(key.encode("ascii"))
    except (ValueError, TypeError):
        raise SystemExit("Existing encryption key is invalid. Do not overwrite it if connections already exist.")
    print("Connection encryption key already configured.")
else:
    set_key(str(env), "CONNECTION_ENCRYPTION_KEY", Fernet.generate_key().decode())
    print("Connection encryption key configured. Keep backend/.env private.")
