"""Builds the shared RAG components from settings. Cached per process; tests override the FastAPI dependencies."""
from functools import lru_cache

from app.config import get_settings
from app.llm.client import LLMClient
from app.llm.prompts import PromptBundle, load_prompts
from app.rag.chunking.fixed import FixedSizeChunker
from app.rag.embeddings.service import Embedder, MiniLMEmbedder
from app.rag.ingestion.pipeline import IngestionPipeline
from app.rag.retrieval.base import Retriever
from app.rag.retrieval.vector import VectorRetriever
from app.rag.vectorstore.chroma_repository import ChromaRepository
from app.services.chat import ChatService


@lru_cache
def get_embedder() -> Embedder:
    return MiniLMEmbedder()


@lru_cache
def get_repository() -> ChromaRepository:
    s = get_settings()
    return ChromaRepository(s.chroma_dir, s.chroma_collection, get_embedder().model_name)


def get_chunker() -> FixedSizeChunker:
    s = get_settings()
    return FixedSizeChunker(s.chunk_size, s.chunk_overlap)


def get_pipeline() -> IngestionPipeline:
    return IngestionPipeline(get_repository(), get_embedder(), get_chunker())


@lru_cache
def get_llm_client() -> LLMClient:
    """One HTTP client per process; the model itself is loaded once by the llama.cpp server."""
    s = get_settings()
    return LLMClient(s.llm_base_url, s.llm_model, temperature=s.llm_temperature, max_tokens=s.llm_max_tokens,
                     timeout_seconds=s.llm_timeout_seconds, enable_thinking=s.llm_enable_thinking,
                     reasoning_budget=s.llm_reasoning_budget)


@lru_cache
def get_prompts() -> PromptBundle:
    s = get_settings()
    return load_prompts(s.prompts_dir, s.prompt_version)


def get_chat_service() -> ChatService:
    s = get_settings()
    return ChatService(
        get_retriever(), get_llm_client(), get_prompts(),
        max_message_chars=s.chat_max_message_chars, context_chunks=s.chat_context_chunks,
        context_char_budget=s.chat_context_char_budget, prompt_char_budget=s.chat_prompt_char_budget,
        history_message_chars=s.chat_history_message_chars, max_retrieval_query_chars=s.retrieval_max_query_chars,
    )


def get_retriever() -> Retriever:
    s = get_settings()
    return VectorRetriever(
        get_repository(), get_embedder(),
        default_top_k=s.retrieval_top_k, max_top_k=s.retrieval_max_top_k,
        similarity_threshold=s.similarity_threshold, max_query_chars=s.retrieval_max_query_chars,
    )
