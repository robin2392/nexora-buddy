"""LIVE tests: they start the REAL local Gemma through scripts/start_llm.ps1 and run real inference.

Opt-in only (excluded from the default run):   pytest -m live
Needs the llama.cpp build and GGUF model from the project's LocalAI folder, ~5.5 GB of free RAM and a few minutes.
"""
import json
import os
import shutil
import socket
import subprocess
import time
from pathlib import Path

import pytest

from app.config import BACKEND_ROOT, PROJECT_ROOT, Settings
from app.llm.client import LLMClient

LIVE_PORT = 8090  # deliberately not the app default (8081) nor 8080, so a developer's own servers are never touched
REPORT = BACKEND_ROOT / "data" / "live_run.jsonl"
POWERSHELL = shutil.which("powershell") or shutil.which("pwsh")


def pytest_collection_modifyitems(items):
    for item in items:
        if "tests/live" in item.nodeid.replace("\\", "/"):
            item.add_marker(pytest.mark.live)


def _port_in_use(port: int) -> bool:
    with socket.socket() as s:
        s.settimeout(1)
        return s.connect_ex(("127.0.0.1", port)) == 0


@pytest.fixture(scope="session")
def live_server(tmp_path_factory):
    if POWERSHELL is None:
        pytest.fail("PowerShell is required to run scripts/start_llm.ps1")
    if _port_in_use(LIVE_PORT):
        pytest.fail(f"Port {LIVE_PORT} is already in use; free it before running the live tests.")
    log_path = tmp_path_factory.mktemp("llm") / "llama-server.log"
    env = {**os.environ, "LLAMA_PORT": str(LIVE_PORT)}
    started = time.perf_counter()
    with open(log_path, "wb") as log:
        proc = subprocess.Popen([POWERSHELL, "-NoProfile", "-ExecutionPolicy", "Bypass", "-File",
                                 str(PROJECT_ROOT / "scripts" / "start_llm.ps1")],
                                env=env, stdout=log, stderr=subprocess.STDOUT)
    try:
        import httpx

        deadline = time.time() + 240
        while time.time() < deadline:
            if proc.poll() is not None:
                pytest.fail("start_llm.ps1 exited early:\n" + log_path.read_text(errors="replace")[-2000:])
            try:
                if httpx.get(f"http://127.0.0.1:{LIVE_PORT}/health", timeout=2).status_code == 200:
                    break
            except httpx.HTTPError:
                pass
            time.sleep(0.5)
        else:
            pytest.fail("llama-server did not become healthy within 240 s")
        yield {"pid": proc.pid, "port": LIVE_PORT, "startup_s": round(time.perf_counter() - started, 1)}
    finally:
        subprocess.run(["taskkill", "/PID", str(proc.pid), "/T", "/F"], capture_output=True)  # stops only what we started


@pytest.fixture(scope="session")
def live_llm(live_server):
    s = Settings(_env_file=None)  # the shipped defaults
    client = LLMClient(f"http://127.0.0.1:{live_server['port']}/v1", s.llm_model, temperature=s.llm_temperature,
                       max_tokens=s.llm_max_tokens, timeout_seconds=s.llm_timeout_seconds,
                       enable_thinking=s.llm_enable_thinking)
    yield client
    client.close()


@pytest.fixture(scope="session")
def live_prompts():
    from app.llm.prompts import load_prompts

    return load_prompts(PROJECT_ROOT / "config" / "prompts", "v1")


@pytest.fixture()
def live_chat(sample_kb, embedder, live_llm, live_prompts):
    """The real ChatService: real retrieval over the sample documents, real prompts, real Gemma."""
    from app.config import Settings
    from app.rag.retrieval.vector import VectorRetriever
    from tests.conftest import make_chat_service

    cfg = Settings(_env_file=None)
    retriever = VectorRetriever(sample_kb, embedder, default_top_k=cfg.retrieval_top_k,
                                max_top_k=cfg.retrieval_max_top_k, similarity_threshold=cfg.similarity_threshold,
                                max_query_chars=cfg.retrieval_max_query_chars)
    return make_chat_service(retriever, live_llm, live_prompts)


@pytest.fixture(scope="session")
def record():
    """Append a result line to backend/data/live_run.jsonl (git-ignored) for the completion report."""
    REPORT.parent.mkdir(parents=True, exist_ok=True)

    def _record(name: str, **fields):
        with open(REPORT, "a", encoding="utf-8") as f:
            f.write(json.dumps({"test": name, **fields}) + "\n")

    return _record
