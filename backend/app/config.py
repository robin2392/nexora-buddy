"""Central configuration. Every tunable comes from environment variables / .env."""
from functools import lru_cache
from pathlib import Path

from pydantic import field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

PROJECT_ROOT = Path(__file__).resolve().parents[2]
BACKEND_ROOT = PROJECT_ROOT / "backend"


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=str(PROJECT_ROOT / ".env"), env_file_encoding="utf-8", extra="ignore"
    )

    app_env: str = "development"
    database_url: str = f"sqlite:///{(BACKEND_ROOT / 'data' / 'nexora.db').as_posix()}"
    session_cookie_name: str = "nexora_session"
    session_ttl_hours: int = 8
    cookie_secure: bool = False
    cors_origins: str = "http://localhost:5173"
    seed_password: str = "Welcome@123"

    # LLM (llama.cpp server, OpenAI-compatible API). Port 8081 so it never collides with a hand-started server on 8080.
    llm_base_url: str = "http://127.0.0.1:8081/v1"
    llm_model: str = "gemma-4-e4b"  # label sent to the server; the launcher sets the same value as --alias
    llm_temperature: float = 0.2
    llm_max_tokens: int = 500
    llm_timeout_seconds: int = 180  # CPU inference: ~12 tokens/s plus prompt processing
    llm_warmup: bool = True  # prime the model's prompt cache at start-up (background, best effort)
    llm_reasoning_budget: int = 0  # tokens the model may spend thinking when thinking is off; 0 = none
    llm_enable_thinking: bool = False  # Gemma 4 "thinks" by default and can spend the whole budget doing so

    # Chat
    prompts_dir: str = str(PROJECT_ROOT / "config" / "prompts")
    prompt_version: str = "v2"
    log_level: str = "INFO"
    chat_max_message_chars: int = 1000
    chat_history_messages: int = 6        # most recent messages sent to the model as (non-evidence) history
    chat_history_message_chars: int = 600  # each history message is truncated to this
    chat_context_chunks: int = 5          # chunks passed to the model. Measured on 18 questions: 4 -> 16/18 key facts
                                          # present in context, 5 -> 17/18 (the 18th is the known vague-query gap)
    chat_context_char_budget: int = 4500  # total characters of retrieved text (slot context is only 4096 tokens)
    chat_prompt_char_budget: int = 10000  # whole prompt; oldest history is dropped first when over (~3 chars/token)

    # Actions (work from home / asset / software requests raised from the chat)
    actions_enabled: bool = True
    action_prompt_version: str = "v1"
    action_secret: str = ""               # signs confirmation tokens; empty = random per process (previews die on restart)
    action_token_ttl_minutes: int = 10
    action_max_pending_per_user: int = 10  # requests waiting for review, per user

    # RAG
    chroma_dir: str = str(BACKEND_ROOT / "data" / "chroma")
    chroma_collection: str = "nexora_docs"
    documents_dir: str = str(BACKEND_ROOT / "data" / "documents")
    manifest_file: str = "manifest.yaml"  # inside documents_dir
    chunk_size: int = 500      # measured best on the sample docs: 16/16 top-1 vs 14/16 at 800 (see README)
    chunk_overlap: int = 100
    retrieval_top_k: int = 5
    retrieval_max_top_k: int = 10
    retrieval_max_query_chars: int = 1000
    similarity_threshold: float = 0.20  # cosine similarity; chunks scoring below are dropped

    @field_validator("chroma_dir", "documents_dir", "prompts_dir")
    @classmethod
    def _abs_path(cls, v: str) -> str:
        """Relative paths are resolved against the project root, so CWD never matters."""
        p = Path(v).expanduser()
        return str(p if p.is_absolute() else (PROJECT_ROOT / p).resolve())

    @field_validator("database_url")
    @classmethod
    def _abs_sqlite(cls, v: str) -> str:
        prefix = "sqlite:///"
        if v.startswith(prefix):
            rest = v[len(prefix):]
            if rest and not rest.startswith(":memory:") and not Path(rest).is_absolute():
                return prefix + (PROJECT_ROOT / rest).resolve().as_posix()
        return v

    @property
    def cors_origin_list(self) -> list[str]:
        return [o.strip() for o in self.cors_origins.split(",") if o.strip()]


@lru_cache
def get_settings() -> Settings:
    return Settings()
