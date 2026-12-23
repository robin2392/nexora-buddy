"""Signed confirmation token: base64url(JSON payload) + "." + HMAC-SHA256.

It carries the already-validated fields, the user id, a random nonce and an expiry, so no pending record has to be
stored. The browser only hands it back; it cannot edit the fields without breaking the signature.
"""
import base64
import hashlib
import hmac
import json
import time

MAX_TOKEN_CHARS = 4000


class TokenError(Exception):
    """Invalid, tampered or expired. The message is safe to show to the user."""


class TokenInvalid(TokenError):
    pass


class TokenExpired(TokenError):
    pass


def _b64(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).decode().rstrip("=")


def _unb64(text: str) -> bytes:
    return base64.urlsafe_b64decode(text + "=" * (-len(text) % 4))


def _mac(secret: str, body: str) -> str:
    return _b64(hmac.new(secret.encode(), body.encode(), hashlib.sha256).digest())


def sign(secret: str, payload: dict) -> str:
    body = _b64(json.dumps(payload, separators=(",", ":"), sort_keys=True).encode())
    return f"{body}.{_mac(secret, body)}"


def verify(secret: str, token: str, now: float | None = None) -> dict:
    if not isinstance(token, str) or len(token) > MAX_TOKEN_CHARS or token.count(".") != 1:
        raise TokenInvalid("This confirmation is not valid. Please ask me again.")
    body, mac = token.split(".")
    if not hmac.compare_digest(mac, _mac(secret, body)):
        raise TokenInvalid("This confirmation is not valid. Please ask me again.")
    try:
        payload = json.loads(_unb64(body))
    except ValueError as exc:
        raise TokenInvalid("This confirmation is not valid. Please ask me again.") from exc
    if not isinstance(payload, dict) or payload.get("v") != 1 or not isinstance(payload.get("exp"), (int, float)):
        raise TokenInvalid("This confirmation is not valid. Please ask me again.")
    if (time.time() if now is None else now) >= payload["exp"]:
        raise TokenExpired("This preview has expired. Please ask me again.")
    return payload
