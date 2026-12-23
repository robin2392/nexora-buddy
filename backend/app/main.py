from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api import actions, auth, chat, dashboards, retrieval
from app.config import get_settings
from app.database.seed import seed
from app.database.session import SessionLocal, init_db
from app.llm.warmup import start_warm_up_in_background
from app.rag.factory import get_llm_client, get_prompts
from app.observability.logging_config import configure_logging
from app.observability.request_context import install_request_id_middleware


@asynccontextmanager
async def lifespan(_: FastAPI):
    init_db()
    with SessionLocal() as db:
        seed(db)  # no-op when already seeded
    if get_settings().llm_warmup:
        try:
            start_warm_up_in_background(get_llm_client(), get_prompts())
        except Exception:  # noqa: BLE001 - chat reports its own errors; start-up must not depend on the model
            pass
    yield


def create_app() -> FastAPI:
    configure_logging(get_settings().log_level)
    app = FastAPI(title="Nexora Buddy API", version="0.1.0", lifespan=lifespan)
    app.add_middleware(
        CORSMiddleware,
        allow_origins=get_settings().cors_origin_list,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )
    app.include_router(auth.router)
    app.include_router(dashboards.router)
    app.include_router(retrieval.router)
    app.include_router(chat.router)
    app.include_router(actions.router)
    install_request_id_middleware(app)

    @app.get("/api/health", tags=["meta"])
    def health():
        return {"status": "ok"}

    return app


app = create_app()
