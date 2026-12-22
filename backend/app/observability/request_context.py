"""Per-request id, exposed to logs and to the client via the X-Request-ID response header."""
import contextvars
import uuid

from fastapi import FastAPI, Request

_request_id: contextvars.ContextVar[str] = contextvars.ContextVar("request_id", default="-")


def get_request_id() -> str:
    return _request_id.get()


def install_request_id_middleware(app: FastAPI) -> None:
    @app.middleware("http")
    async def request_id_middleware(request: Request, call_next):
        # Always generated server-side: a client-supplied id could be used to forge log lines.
        token = _request_id.set(uuid.uuid4().hex[:12])
        try:
            response = await call_next(request)
            response.headers["X-Request-ID"] = _request_id.get()
            return response
        finally:
            _request_id.reset(token)
