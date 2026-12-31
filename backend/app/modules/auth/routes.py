"""Registration, login, cookie refresh rotation, logout and current-user endpoints."""
from datetime import timedelta
from typing import Annotated
from uuid import uuid4
import jwt
from fastapi import APIRouter, Depends, HTTPException, Request, Response, status
from fastapi.responses import JSONResponse
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy import select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.api.dependencies.auth import get_current_user
from app.core.config import get_settings
from app.database.session import get_db
from app.models.auth_session import AuthSession
from app.security.account_lifecycle import issue_account_token, consume_account_token
from app.models.user import User
from app.modules.auth.schemas import (LoginRequest, RegisterRequest, TokenPair, UserRead,
                                      AccountEmailRequest, AccountTokenRequest,
                                      PasswordResetRequest, AccountActionResponse)
from app.security.auth_rate_limit import enforce_auth_rate_limit
from app.security.csrf import issue_csrf_token, verify_csrf_token
from app.security.passwords import hash_password, verify_password, password_needs_rehash
from app.security.tokens import create_access_token, decode_access_token, new_refresh_token, token_digest, utcnow, REFRESH_DAYS

router = APIRouter(prefix="/auth", tags=["authentication"])
_bearer = HTTPBearer(auto_error=False)
_CSRF_COOKIE = "investai_csrf"


def _refresh_cookie_name() -> str:
    return "__Secure-investai_refresh" if get_settings().refresh_cookie_secure else "investai_refresh"


def _cookie_options() -> dict:
    settings = get_settings()
    return {
        "httponly": True,
        "secure": settings.refresh_cookie_secure,
        "samesite": "lax",
        "path": f"{settings.api_v1_prefix}/auth",
        "max_age": REFRESH_DAYS * 24 * 60 * 60,
    }


def _set_session_cookies(response: Response, refresh_token: str, session_id: str) -> None:
    options = _cookie_options()
    response.set_cookie(_refresh_cookie_name(), refresh_token, **options)
    response.set_cookie(_CSRF_COOKIE, issue_csrf_token(session_id, refresh_token),
                        httponly=False, secure=options["secure"], samesite="lax",
                        path="/", max_age=options["max_age"])


def _clear_session_cookies(response: Response) -> None:
    options = _cookie_options()
    response.delete_cookie(_refresh_cookie_name(), path=options["path"], secure=options["secure"],
                           httponly=True, samesite="lax")
    response.delete_cookie(_CSRF_COOKIE, path="/", secure=options["secure"],
                           httponly=False, samesite="lax")


def _cleared_error(status_code: int, detail: str) -> JSONResponse:
    result = JSONResponse(status_code=status_code, content={"detail": detail})
    _clear_session_cookies(result)
    return result


def _require_allowed_origin(request: Request) -> None:
    origin = request.headers.get("origin")
    allowed = get_settings().cors_origin_list()
    if not origin or origin.rstrip("/") not in allowed:
        raise HTTPException(status_code=403, detail="Origem não autorizada para renovação de sessão.")


def _issue(db: Session, user: User, session_id: str | None = None,
           expected_refresh_hash: str | None = None) -> tuple[TokenPair, str, str]:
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
            raise HTTPException(status_code=401, detail="Sessão inválida ou já renovada.")
    db.commit()
    pair = TokenPair(access_token=create_access_token(user.id, session_id, user.role), user=user)
    return pair, refresh, session_id


def _complete_login(response: Response, db: Session, user: User) -> TokenPair:
    pair, refresh, session_id = _issue(db, user)
    _set_session_cookies(response, refresh, session_id)
    return pair


@router.post("/register", response_model=AccountActionResponse, status_code=202)
def register(payload: RegisterRequest, request: Request,
             db: Annotated[Session, Depends(get_db)]):
    email = str(payload.email).strip().lower()
    enforce_auth_rate_limit(request, action="register", identity=email, limit=5,
                            window_seconds=3600, ip_limit=30, ip_window_seconds=3600)
    user = db.scalar(select(User).where(User.email == email))
    if user is None:
        user = User(email=email, display_name=payload.display_name.strip(),
                    password_hash=hash_password(payload.password), role="USER",
                    is_active=True, email_verified=False)
        db.add(user)
        try:
            db.flush()
        except IntegrityError:
            db.rollback()
            user = db.scalar(select(User).where(User.email == email))
    if user is not None and user.is_active and not user.email_verified:
        issue_account_token(
            db, user_id=user.id, purpose="email_verification",
            deliver=lambda purpose, token: _deliver_account_action(request)(
                user.email, purpose, token,
            ) if _deliver_account_action(request) else None,
        )
    return {"message": "Se a solicitação puder ser processada, você receberá instruções no e-mail informado."}


@router.post("/login", response_model=TokenPair)
def login(payload: LoginRequest, request: Request, response: Response,
          db: Annotated[Session, Depends(get_db)]):
    email = str(payload.email).strip().lower()
    enforce_auth_rate_limit(request, action="login", identity=email, limit=10, window_seconds=60, ip_limit=60, ip_window_seconds=60)
    user = db.scalar(select(User).where(User.email == email))
    if user is None or not verify_password(payload.password, user.password_hash) or not user.is_active:
        raise HTTPException(status_code=401, detail="E-mail ou senha inválidos.",
                            headers={"WWW-Authenticate": "Bearer"})
    if not user.email_verified:
        raise HTTPException(status_code=401, detail="E-mail ou senha inválidos.",
                            headers={"WWW-Authenticate": "Bearer"})
    if password_needs_rehash(user.password_hash):
        user.password_hash = hash_password(payload.password)
    return _complete_login(response, db, user)


@router.post("/refresh", response_model=TokenPair)
def refresh(request: Request, response: Response, db: Annotated[Session, Depends(get_db)]):
    _require_allowed_origin(request)
    refresh_token = request.cookies.get(_refresh_cookie_name())
    csrf_cookie = request.cookies.get(_CSRF_COOKIE)
    csrf_header = request.headers.get("x-csrf-token")
    if not refresh_token or not csrf_cookie or not csrf_header:
        return _cleared_error(401, "Sessão ou proteção CSRF ausente.")
    import hmac
    if not hmac.compare_digest(csrf_cookie, csrf_header):
        raise HTTPException(status_code=403, detail="Validação CSRF inválida.")
    old_hash = token_digest(refresh_token)
    enforce_auth_rate_limit(request, action="refresh", identity=old_hash, limit=30, window_seconds=60, ip_limit=120, ip_window_seconds=60)
    now = utcnow()
    session = db.scalar(select(AuthSession).where(
        AuthSession.refresh_token_hash == old_hash, AuthSession.revoked_at.is_(None)))
    if session is None:
        return _cleared_error(401, "Token de renovação inválido ou já utilizado.")
    if not verify_csrf_token(csrf_cookie, session.id, refresh_token):
        return _cleared_error(403, "Validação CSRF inválida.")
    expiry = session.expires_at
    if expiry.tzinfo is None:
        expiry = expiry.replace(tzinfo=now.tzinfo)
    if expiry <= now:
        session.revoked_at = now
        db.commit()
        return _cleared_error(401, "Sessão expirada.")
    user = db.scalar(select(User).where(User.id == session.user_id, User.is_active.is_(True)))
    if user is None:
        session.revoked_at = now
        db.commit()
        return _cleared_error(401, "Sessão inválida.")
    pair, new_refresh, session_id = _issue(db, user, session.id, old_hash)
    _set_session_cookies(response, new_refresh, session_id)
    return pair


@router.post("/logout", status_code=status.HTTP_204_NO_CONTENT)
def logout(response: Response,
           credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(_bearer)],
           db: Annotated[Session, Depends(get_db)]):
    _clear_session_cookies(response)
    if credentials is None:
        return _cleared_error(401, "Autenticação necessária.")
    try:
        claims = decode_access_token(credentials.credentials)
    except jwt.PyJWTError:
        return _cleared_error(401, "Autenticação inválida.")
    session = db.get(AuthSession, claims.get("sid"))
    if session is None or str(session.user_id) != claims.get("sub") or session.revoked_at is not None:
        return _cleared_error(401, "Sessão inválida.")
    session.revoked_at = utcnow()
    db.commit()
    return None


@router.get("/me", response_model=UserRead)
def me(user: Annotated[User, Depends(get_current_user)]):
    return user


_ACCOUNT_GENERIC_MESSAGE = (
    "Se os dados corresponderem a uma conta elegível, enviaremos as próximas instruções."
)


def _deliver_account_action(request: Request):
    """Return an explicitly configured delivery adapter; no provider is bundled."""
    return getattr(request.app.state, "account_email_sender", None)


@router.post("/email/verification/request", response_model=AccountActionResponse, status_code=202)
def request_email_verification(
    payload: AccountEmailRequest,
    request: Request,
    db: Annotated[Session, Depends(get_db)],
):
    email = str(payload.email).strip().lower()
    enforce_auth_rate_limit(
        request, action="email_verification_request", identity=email,
        limit=3, window_seconds=3600, ip_limit=15, ip_window_seconds=3600,
    )
    user = db.scalar(select(User).where(User.email == email, User.is_active.is_(True)))
    if user is not None and not user.email_verified:
        issue_account_token(
            db, user_id=user.id, purpose="email_verification",
            deliver=lambda purpose, token: _deliver_account_action(request)(
                user.email, purpose, token,
            ) if _deliver_account_action(request) else None,
        )
    return {"message": _ACCOUNT_GENERIC_MESSAGE}


@router.post("/email/verification/confirm", response_model=AccountActionResponse)
def confirm_email(
    payload: AccountTokenRequest,
    request: Request,
    db: Annotated[Session, Depends(get_db)],
):
    enforce_auth_rate_limit(
        request, action="email_verification_confirm",
        identity=token_digest(payload.token), limit=10, window_seconds=3600,
        ip_limit=30, ip_window_seconds=3600,
    )
    user_id = consume_account_token(
        db, raw_token=payload.token, purpose="email_verification",
    )
    if user_id is None:
        raise HTTPException(status_code=400, detail="Link inválido ou expirado.")
    user = db.get(User, user_id)
    if user is None or not user.is_active:
        db.rollback()
        raise HTTPException(status_code=400, detail="Link inválido ou expirado.")
    user.email_verified = True
    db.commit()
    return {"message": "E-mail confirmado com sucesso."}


@router.post("/password/forgot", response_model=AccountActionResponse, status_code=202)
def request_password_reset(
    payload: AccountEmailRequest,
    request: Request,
    db: Annotated[Session, Depends(get_db)],
):
    email = str(payload.email).strip().lower()
    enforce_auth_rate_limit(
        request, action="password_reset_request", identity=email,
        limit=3, window_seconds=3600, ip_limit=15, ip_window_seconds=3600,
    )
    user = db.scalar(select(User).where(User.email == email, User.is_active.is_(True)))
    if user is not None:
        issue_account_token(
            db, user_id=user.id, purpose="password_reset",
            deliver=lambda purpose, token: _deliver_account_action(request)(
                user.email, purpose, token,
            ) if _deliver_account_action(request) else None,
        )
    return {"message": _ACCOUNT_GENERIC_MESSAGE}


@router.post("/password/reset", response_model=AccountActionResponse)
def reset_password(
    payload: PasswordResetRequest,
    request: Request,
    db: Annotated[Session, Depends(get_db)],
):
    enforce_auth_rate_limit(
        request, action="password_reset_confirm",
        identity=token_digest(payload.token), limit=10, window_seconds=3600,
        ip_limit=30, ip_window_seconds=3600,
    )
    user_id = consume_account_token(
        db, raw_token=payload.token, purpose="password_reset",
    )
    if user_id is None:
        raise HTTPException(status_code=400, detail="Link inválido ou expirado.")
    user = db.get(User, user_id)
    if user is None or not user.is_active:
        db.rollback()
        raise HTTPException(status_code=400, detail="Link inválido ou expirado.")
    user.password_hash = hash_password(payload.new_password)
    db.execute(
        update(AuthSession)
        .where(AuthSession.user_id == user.id, AuthSession.revoked_at.is_(None))
        .values(revoked_at=utcnow())
    )
    db.commit()
    return {"message": "Senha redefinida. Entre novamente com a nova senha."}
