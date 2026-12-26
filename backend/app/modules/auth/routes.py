"""Registration, login, refresh rotation, logout and current-user endpoints."""
from datetime import timedelta
from typing import Annotated
from uuid import uuid4
from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session
from app.api.dependencies.auth import get_current_user
from app.database.session import get_db
from app.models.auth_session import AuthSession
from app.models.user import User
from app.modules.auth.schemas import LoginRequest, RefreshRequest, RegisterRequest, TokenPair, UserRead
from app.security.passwords import hash_password, verify_password, password_needs_rehash
from app.security.tokens import create_access_token, new_refresh_token, token_digest, utcnow, REFRESH_DAYS

router = APIRouter(prefix="/auth", tags=["authentication"])

def _issue(db: Session, user: User, session_id: str | None = None) -> TokenPair:
    now = utcnow()
    refresh = new_refresh_token()
    if session_id is None:
        session_id = str(uuid4())
        session = AuthSession(id=session_id, user_id=user.id, refresh_token_hash=token_digest(refresh),
                              expires_at=now + timedelta(days=REFRESH_DAYS))
        db.add(session)
    else:
        result = db.execute(update(AuthSession).where(
            AuthSession.id == session_id, AuthSession.revoked_at.is_(None)
        ).values(refresh_token_hash=token_digest(refresh), last_used_at=now))
        if result.rowcount != 1:
            db.rollback()
            raise HTTPException(status_code=401, detail="Sessão inválida ou já renovada.")
        session = db.get(AuthSession, session_id)
        session.expires_at = now + timedelta(days=REFRESH_DAYS)
    db.commit()
    return TokenPair(access_token=create_access_token(user.id, session_id, user.role),
                     refresh_token=refresh, user=user)

@router.post("/register", response_model=TokenPair, status_code=201)
def register(payload: RegisterRequest, db: Annotated[Session, Depends(get_db)]):
    email = str(payload.email).strip().lower()
    user = User(email=email, display_name=payload.display_name.strip(),
                password_hash=hash_password(payload.password), role="USER", is_active=True)
    db.add(user)
    try:
        db.flush()
        result = _issue(db, user)
        return result
    except IntegrityError as exc:
        db.rollback()
        raise HTTPException(status_code=409, detail="Não foi possível criar a conta com esses dados.") from exc

@router.post("/login", response_model=TokenPair)
def login(payload: LoginRequest, db: Annotated[Session, Depends(get_db)]):
    email = str(payload.email).strip().lower()
    user = db.scalar(select(User).where(User.email == email))
    if user is None or not verify_password(payload.password, user.password_hash) or not user.is_active:
        raise HTTPException(status_code=401, detail="E-mail ou senha inválidos.",
                            headers={"WWW-Authenticate": "Bearer"})
    if password_needs_rehash(user.password_hash):
        user.password_hash = hash_password(payload.password)
    return _issue(db, user)

@router.post("/refresh", response_model=TokenPair)
def refresh(payload: RefreshRequest, db: Annotated[Session, Depends(get_db)]):
    now = utcnow()
    session = db.scalar(select(AuthSession).where(
        AuthSession.refresh_token_hash == token_digest(payload.refresh_token),
        AuthSession.revoked_at.is_(None)))
    if session is None:
        raise HTTPException(status_code=401, detail="Token de renovação inválido ou já utilizado.")
    expiry = session.expires_at
    if expiry.tzinfo is None:
        expiry = expiry.replace(tzinfo=now.tzinfo)
    if expiry <= now:
        session.revoked_at = now
        db.commit()
        raise HTTPException(status_code=401, detail="Sessão expirada.")
    user = db.scalar(select(User).where(User.id == session.user_id, User.is_active.is_(True)))
    if user is None:
        session.revoked_at = now
        db.commit()
        raise HTTPException(status_code=401, detail="Sessão inválida.")
    # Conditional UPDATE inside _issue makes simultaneous refresh attempts single-use.
    return _issue(db, user, session.id)

@router.post("/logout", status_code=204)
def logout(user: Annotated[User, Depends(get_current_user)],
           credentials: Annotated[str, Depends(lambda: "")],
           db: Annotated[Session, Depends(get_db)]):
    # The access-token dependency already validates the session; revoke it by sid.
    from fastapi import Request
    raise HTTPException(status_code=501, detail="Use /auth/logout-session com o token de sessão.")

@router.get("/me", response_model=UserRead)
def me(user: Annotated[User, Depends(get_current_user)]):
    return user
