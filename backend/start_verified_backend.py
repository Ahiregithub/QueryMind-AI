"""Start the local API only after a real Groq completion succeeds.

The key is entered privately and saved only after verification.
"""
from getpass import getpass
import os
from pathlib import Path

from dotenv import load_dotenv, set_key
from groq import Groq, APIError, APIStatusError
import uvicorn

from app.config import get_settings

BASE = Path(__file__).resolve().parent
ENV = BASE / ".env"
load_dotenv(ENV, override=True)
get_settings.cache_clear()
settings = get_settings()
model = settings.groq_model
key = settings.groq_api_key.get_secret_value().strip()


def verify(candidate: str) -> bool:
    if not candidate or not candidate.startswith("gsk_") or "..." in candidate:
        print("A complete Groq API key is required.")
        return False
    try:
        with Groq(api_key=candidate, timeout=20, max_retries=0) as client:
            reply = client.chat.completions.create(
                model=model,
                messages=[{"role": "user", "content": "Reply with the single word OK."}],
                max_completion_tokens=128,
            )
            if not reply.choices:
                print("Groq returned no response.")
                return False
        print("Live Groq chat completion verified.")
        return True
    except APIStatusError as exc:
        print(f"Groq completion failed: HTTP {exc.status_code}.")
        return False
    except APIError:
        print("Groq connection failed. Check your internet connection.")
        return False


if not verify(key):
    print("Create a new key at https://console.groq.com/keys if your current key was revoked.")
    key = getpass("Paste the complete active Groq API key (hidden): ").strip()
    if not verify(key):
        raise SystemExit("Backend not started. Groq verification failed.")
    set_key(str(ENV), "GROQ_API_KEY", key)
    print("Verified key saved privately.")
os.environ["GROQ_API_KEY"] = key
get_settings.cache_clear()
print("Starting the verified backend on http://127.0.0.1:8000")
uvicorn.run("app.main:app", host="127.0.0.1", port=8000, reload=False)
