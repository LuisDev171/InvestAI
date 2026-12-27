"""Registration, login, refresh rotation, logout and current-user endpoints."""
from datetime import timedelta
from typing import Annotated
from uuid import uuid4
import jwt
from fastapi import APIRouter, Depends, HTTPException, Request, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy import select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session
from app.api.dependencies.auth import get_current_user
from app.database.session import get_db
from app.models.auth_session import AuthSession
from app.models.user import User
from app.modules.auth.schemas import LoginRequest, RefreshRequest, RegisterRequest, TokenPair, UserRead
from app.security.auth_rate_limit import enforce_auth_rate_limit
from app.security.passwords import hash_password, verify_password, password_needs_rehash
from app.security.tokens import create_access_token, decode_access_token, new_refresh_token, token_digest, utcnow, REFRESH_DAYS

router = APIRouter(prefix="/auth", tags=["authentication"])
_bearer = HTTPBearer(auto_error=False)

def _issue(db: Session, user: User, session_id: str | None = None,
           expected_refresh_hash: str | None = None) -> TokenPair:
    now = utcnow()
    refresh = new_refresh_token()
    if session_id is None:
        session_id = str(uuid4())
        db.add(AuthSession(id=session_id, user_id=user.id, refresh_token_hash=token_digest(refresh),
                           expires_at=now + timedelta(days=REFRESH_DAYS)))
    else:
        result = db.execute(update(AuthSession).where(
            AuthSession.id == session_id,
            AuthSession.revoked_at.is_(None),
            AuthSession.refresh_token_hash == expected_refresh_hash,
            AuthSession.expires_at > now
        ).execution_options(synchronize_session=False).values(refresh_token_hash=token_digest(refresh),
                 expires_at=now + timedelta(days=REFRESH_DAYS), last_used_at=now))
        if result.rowcount != 1:
            db.rollback()
            raise HTTPException(status_code=401, detail="Token de renovação inválido ou já utilizado.")
    db.commit()
    return TokenPair(access_token=create_access_token(user.id, session_id, user.role),
                     refresh_token=refresh, user=user)

@router.post("/register", response_model=TokenPair, status_code=201)
def register(payload: RegisterRequest, request: Request, db: Annotated[Session, Depends(get_db)]):
    email = str(payload.email).strip().lower()
    enforce_auth_rate_limit(request, action="register", identity=email, limit=5, window_seconds=3600, ip_limit=30, ip_window_seconds=3600)
    user = User(email=email, display_name=payload.display_name.strip(),
                password_hash=hash_password(payload.password), role="USER", is_active=True)
    db.add(user)
    try:
        db.flush()
        return _issue(db, user)
    except IntegrityError as exc:
        db.rollback()
        raise HTTPException(status_code=409, detail="Não foi possível criar a conta com esses dados.") from exc

@router.post("/login", response_model=TokenPair)
def login(payload: LoginRequest, request: Request, db: Annotated[Session, Depends(get_db)]):
    email = str(payload.email).strip().lower()
    enforce_auth_rate_limit(request, action="login", identity=email, limit=10, window_seconds=60, ip_limit=60, ip_window_seconds=60)
    user = db.scalar(select(User).where(User.email == email))
    if user is None or not verify_password(payload.password, user.password_hash) or not user.is_active:
        raise HTTPException(status_code=401, detail="E-mail ou senha inválidos.",
                            headers={"WWW-Authenticate": "Bearer"})
    if password_needs_rehash(user.password_hash):
        user.password_hash = hash_password(payload.password)
    return _issue(db, user)

@router.post("/refresh", response_model=TokenPair)
def refresh(payload: RefreshRequest, request: Request, db: Annotated[Session, Depends(get_db)]):
    old_hash = token_digest(payload.refresh_token)
    enforce_auth_rate_limit(request, action="refresh", identity=old_hash, limit=30, window_seconds=60, ip_limit=120, ip_window_seconds=60)
    now = utcnow()
    session = db.scalar(select(AuthSession).where(
        AuthSession.refresh_token_hash == old_hash, AuthSession.revoked_at.is_(None)))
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
    return _issue(db, user, session.id, old_hash)

@router.post("/logout", status_code=status.HTTP_204_NO_CONTENT)
def logout(credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(_bearer)],
           db: Annotated[Session, Depends(get_db)]):
    if credentials is None:
        raise HTTPException(status_code=401, detail="Autenticação necessária.")
    try:
        claims = decode_access_token(credentials.credentials)
    except jwt.PyJWTError:
        raise HTTPException(status_code=401, detail="Autenticação inválida.")
    session = db.get(AuthSession, claims.get("sid"))
    if session is None or str(session.user_id) != claims.get("sub") or session.revoked_at is not None:
        raise HTTPException(status_code=401, detail="Sessão inválida.")
    session.revoked_at = utcnow()
    db.commit()
    return None

@router.get("/me", response_model=UserRead)
def me(user: Annotated[User, Depends(get_current_user)]):
    return user
