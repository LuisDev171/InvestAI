"""Account lifecycle token issuance and atomic consumption."""
from datetime import timedelta
import secrets
from collections.abc import Callable

from sqlalchemy import update
from sqlalchemy.orm import Session

from app.models.account_action_token import AccountActionToken
from app.security.tokens import token_digest, utcnow

EMAIL_VERIFICATION_TTL = timedelta(hours=24)
PASSWORD_RESET_TTL = timedelta(minutes=30)


def issue_account_token(
    db: Session,
    *,
    user_id: int,
    purpose: str,
    deliver: Callable[[str, str], None] | None,
) -> None:
    """Invalidate previous tokens, persist only a digest, then hand off delivery."""
    ttl = EMAIL_VERIFICATION_TTL if purpose == "email_verification" else PASSWORD_RESET_TTL
    raw_token = secrets.token_urlsafe(32)
    now = utcnow()
    db.execute(
        update(AccountActionToken)
        .where(
            AccountActionToken.user_id == user_id,
            AccountActionToken.purpose == purpose,
            AccountActionToken.used_at.is_(None),
        )
        .values(used_at=now)
    )
    db.add(
        AccountActionToken(
            user_id=user_id,
            purpose=purpose,
            token_hash=token_digest(raw_token),
            expires_at=now + ttl,
        )
    )
    db.commit()
    if deliver is not None:
        deliver(purpose, raw_token)


def consume_account_token(
    db: Session,
    *,
    raw_token: str,
    purpose: str,
) -> int | None:
    """Atomically mark a valid token used; only one concurrent caller can win."""
    now = utcnow()
    result = db.execute(
        update(AccountActionToken)
        .where(
            AccountActionToken.token_hash == token_digest(raw_token),
            AccountActionToken.purpose == purpose,
            AccountActionToken.used_at.is_(None),
            AccountActionToken.expires_at > now,
        )
        .values(used_at=now)
        .execution_options(synchronize_session=False)
    )
    if result.rowcount != 1:
        db.rollback()
        return None
    token = db.query(AccountActionToken).filter_by(
        token_hash=token_digest(raw_token), purpose=purpose
    ).one()
    return token.user_id
