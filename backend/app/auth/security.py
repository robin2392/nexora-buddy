"""Password hashing and session-token helpers."""
import hashlib
import secrets

import bcrypt


def hash_password(password: str) -> str:
    # bcrypt only reads the first 72 bytes; truncate explicitly so behaviour is predictable.
    return bcrypt.hashpw(password.encode()[:72], bcrypt.gensalt()).decode()


def verify_password(password: str, password_hash: str) -> bool:
    try:
        return bcrypt.checkpw(password.encode()[:72], password_hash.encode())
    except ValueError:
        return False


# A real bcrypt hash verified when the email is unknown, so login timing doesn't reveal valid emails.
_DUMMY_HASH = hash_password(secrets.token_urlsafe(16))


def verify_dummy() -> None:
    verify_password("x", _DUMMY_HASH)


def new_session_token() -> str:
    return secrets.token_urlsafe(32)


def hash_token(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()
