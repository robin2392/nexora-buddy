"""Login / logout / session lookup. Raw tokens are never stored or logged."""
from datetime import datetime, timedelta, timezone

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.auth.security import hash_token, new_session_token, verify_dummy, verify_password
from app.config import get_settings
from app.models import AuthSession, User


def authenticate(db: Session, email: str, password: str) -> User | None:
    user = db.scalar(select(User).where(User.email == email.strip().lower()))
    if user is None:
        verify_dummy()
        return None
    if not user.is_active or not verify_password(password, user.password_hash):
        return None
    return user


def create_session(db: Session, user: User) -> str:
    token = new_session_token()
    ttl = timedelta(hours=get_settings().session_ttl_hours)
    db.add(AuthSession(
        token_hash=hash_token(token),
        user_id=user.id,
        expires_at=datetime.now(timezone.utc) + ttl,
    ))
    db.commit()
    return token


def _aware(dt: datetime) -> datetime:
    # SQLite returns naive datetimes; we always store UTC.
    return dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)


def get_user_for_token(db: Session, token: str | None) -> User | None:
    if not token:
        return None
    sess = db.scalar(select(AuthSession).where(AuthSession.token_hash == hash_token(token)))
    if sess is None:
        return None
    if _aware(sess.expires_at) <= datetime.now(timezone.utc):
        db.delete(sess)
        db.commit()
        return None
    user = sess.user
    return user if user.is_active else None


def destroy_session(db: Session, token: str | None) -> None:
    if not token:
        return
    sess = db.scalar(select(AuthSession).where(AuthSession.token_hash == hash_token(token)))
    if sess:
        db.delete(sess)
        db.commit()
