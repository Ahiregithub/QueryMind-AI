from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.security import configured_secret, current_user, issue_token, passwords
from app.database.connection import get_app_session
from app.models.entities import User
from app.schemas.auth import LoginRequest, RegisterRequest, TokenResponse, UserResponse

router = APIRouter(prefix="/api/auth", tags=["Authentication"])
DUMMY_HASH = passwords.hash("dummy-login-timing-placeholder")


@router.post("/register", response_model=UserResponse, status_code=201)
def register(body: RegisterRequest, session: Session = Depends(get_app_session)):
    configured_secret()
    name = body.name.strip()
    if not name:
        raise HTTPException(status_code=422, detail="Name is required")
    user = User(name=name, email=str(body.email).casefold(), password_hash=passwords.hash(body.password))
    try:
        session.add(user)
        session.commit()
    except IntegrityError:
        session.rollback()
        raise HTTPException(status_code=409, detail="Account could not be created")
    session.refresh(user)
    return user


@router.post("/login", response_model=TokenResponse)
def login(body: LoginRequest, session: Session = Depends(get_app_session)):
    configured_secret()
    user = session.scalar(select(User).where(User.email == str(body.email).casefold()))
    valid = passwords.verify(body.password, user.password_hash if user else DUMMY_HASH)
    if not valid or user is None or not user.is_active:
        raise HTTPException(status_code=401, detail="Invalid email or password")
    return TokenResponse(access_token=issue_token(user.id))


@router.get("/me", response_model=UserResponse)
def me(user: User = Depends(current_user)):
    return user
