from datetime import datetime, timedelta, timezone

import jwt
from fastapi import Depends, HTTPException
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from pwdlib import PasswordHash
from sqlalchemy.orm import Session

from app.config import get_settings
from app.database.connection import get_app_session
from app.models.entities import User

passwords = PasswordHash.recommended()
bearer = HTTPBearer(auto_error=False)


def configured_secret() -> str:
    try:
        return get_settings().token_secret()
    except ValueError:
        raise HTTPException(status_code=503, detail="Authentication is not configured")


def issue_token(user_id: int) -> str:
    secret = configured_secret()
    now = datetime.now(timezone.utc)
    return jwt.encode(
        {"sub": str(user_id), "iat": now, "exp": now + timedelta(minutes=get_settings().access_token_minutes),
         "iss": "querymind-ai", "aud": "querymind-api"},
        secret, algorithm="HS256",
    )


def current_user(
    credentials: HTTPAuthorizationCredentials | None = Depends(bearer),
    session: Session = Depends(get_app_session),
) -> User:
    invalid = HTTPException(status_code=401, detail="Invalid or expired credentials", headers={"WWW-Authenticate": "Bearer"})
    if credentials is None:
        raise invalid
    secret = configured_secret()
    try:
        claims = jwt.decode(credentials.credentials, secret, algorithms=["HS256"],
                            issuer="querymind-ai", audience="querymind-api",
                            options={"require": ["sub", "iat", "exp"]})
        user_id = int(claims["sub"])
    except (jwt.InvalidTokenError, ValueError, TypeError, OverflowError):
        raise invalid
    user = session.get(User, user_id)
    if user is None or not user.is_active:
        raise invalid
    return user
