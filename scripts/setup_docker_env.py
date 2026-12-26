"""Generate independent local Docker secrets; never change backend/.env."""
import base64
import getpass
import os
import re
import secrets
from pathlib import Path

TARGET = Path(__file__).resolve().parents[1] / ".env.docker"


def make_env(key: str, model: str) -> str:
    if key and not re.fullmatch(r"[A-Za-z0-9_-]+", key):
        raise ValueError("Invalid API key format.")
    if not re.fullmatch(r"[A-Za-z0-9_.:/-]+", model):
        raise ValueError("Invalid model ID format.")
    return "\n".join([
        "# Local Docker demo secrets. Do not commit or share.",
        "MYSQL_ROOT_PASSWORD=" + secrets.token_hex(32),
        "APP_DB_PASSWORD=" + secrets.token_hex(32),
        "BUSINESS_DB_PASSWORD=" + secrets.token_hex(32),
        "JWT_SECRET=" + secrets.token_hex(32),
        "CONNECTION_ENCRYPTION_KEY=" + base64.urlsafe_b64encode(secrets.token_bytes(32)).decode("ascii"),
        "GROQ_API_KEY=" + key,
        "GROQ_MODEL=" + model,
        "",
    ])


def main():
    if TARGET.exists():
        print(".env.docker already exists; keeping its secrets and database credentials.")
        return
    key = getpass.getpass("Groq API key (hidden; Enter to skip AI testing): ").strip()
    model = input("Groq model [openai/gpt-oss-120b]: ").strip() or "openai/gpt-oss-120b"
    try:
        value = make_env(key, model)
    except ValueError as exc:
        raise SystemExit(str(exc)) from None
    try:
        fd = os.open(TARGET, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
        with os.fdopen(fd, "w", encoding="utf-8", newline="\n") as file:
            file.write(value)
    except FileExistsError:
        print(".env.docker already exists; no changes made.")
        return
    print("Created .env.docker (private). Keep it with the Docker volumes.")


if __name__ == "__main__":
    main()
