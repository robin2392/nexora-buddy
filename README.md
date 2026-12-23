# Nexora Buddy

AI-powered onboarding assistant for the fictional **Nexora Technologies**. Everything runs locally: no paid or
external AI APIs.

Status: **Phase 1** (auth, database, dashboards), **Phase 2** (document ingestion, embeddings, ChromaDB,
access-controlled retrieval) and **Phase 3** (local Gemma chat, grounded and cited, with a React chat UI) are
implemented and tested. Agent actions, approval dashboards and hybrid search/reranking are later phases.

## Requirements

| What | Version used |
|---|---|
| Python | 3.12 |
| Packages | `backend/requirements.txt` (FastAPI, SQLAlchemy, bcrypt, ChromaDB 1.5, pypdf, python-docx, fpdf2, pytest) |
| Embedding model | ChromaDB-bundled ONNX `all-MiniLM-L6-v2`, downloaded once (~80 MB) to `~/.cache/chroma`, then offline |
| LLM (Phase 3) | llama.cpp `llama-server` (build 13435) + `gemma-4-E4B-it-qat-UD-Q4_K_XL.gguf`, both under `LocalAI/` (git-ignored) |
| Frontend (Phase 3) | Node 24, Vite 8, React 19, TypeScript, Tailwind 4, Vitest |

Note: `tokenizers` is pinned `<1.0`. ChromaDB's bundled MiniLM calls `Tokenizer.enable_truncation()`, which
`tokenizers` 1.0 removed (found by actually running the model, not just installing it).

## Setup

```powershell
cd backend
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
cd ..
copy .env.example .env            # optional: every setting has a working default

.\backend\.venv\Scripts\python.exe scripts\seed_database.py          # users, checklists, requests
.\backend\.venv\Scripts\python.exe scripts\check_embeddings.py       # downloads + verifies the embedding model
.\backend\.venv\Scripts\python.exe scripts\ingest_documents.py       # index the policy documents
cd backend
.\.venv\Scripts\python.exe -m uvicorn app.main:app --reload          # http://127.0.0.1:8000/docs
```

Demo accounts (password `Welcome@123`, or `SEED_PASSWORD`): `priya.nair@`, `arjun.mehta@`, `meera.joseph@`
(EMPLOYEE), `sneha.kapoor@` (HR), `vikram.singh@` (IT), all `@nexora.example`.

## Running the chat (Phase 3)

Three processes, three terminals. Start the model first; it takes a few seconds to load.

```powershell
.\scripts\start_llm.ps1                    # 1. llama-server on 127.0.0.1:8081 (foreground; Ctrl+C stops it)
cd backend; .\.venv\Scripts\python.exe -m uvicorn app.main:app      # 2. API on :8000
cd frontend; npm install; npm run dev      # 3. UI on http://127.0.0.1:5173 (proxies /api to :8000)
```

`start_llm.ps1 -CheckOnly` validates paths and settings and prints the command without starting anything.
Settings come from the environment, then `.env`, then defaults (`LLAMA_SERVER_EXE`, `LLAMA_MODEL_PATH`,
`LLM_MODEL`, `LLAMA_HOST`, `LLAMA_PORT`, `LLAMA_CTX`, `LLAMA_PARALLEL`, `LLAMA_THREADS`, `LLAMA_REASONING`).
Log in with a demo account, then ask a question. The UI has only login and chat; dashboards and actions come later.

### Data flow

```
browser --(cookie session)--> POST /api/chat
   1. authenticate: identity and role come from the session, never from the message
   2. sanitize the message (length, control characters)
   2b. pure small talk ("hi", "thanks", "bye", "what can you do?") -> canned reply from messages.<version>.yaml; no
       retrieval, no model. The WHOLE message must be one of these short phrases, so "hi, what is the salary
       band?" is not small talk and continues below.
   3. retrieve: VectorRetriever with the caller's role -> ACL-filtered Chroma query (Phase 2, unchanged defaults)
   4. no chunks above the threshold -> canned "no evidence" reply, the model is NOT called
   5. build the prompt: system prompt + history (labelled "not evidence") + DOCUMENTS (untrusted) + QUESTION
   6. llama-server returns JSON {intent, answerable, answer, sources}  (schema-constrained)
   7. backend validation: citations may only reference chunks that were supplied; an uncited answer, a
      prompt/canary leak, or an unsupplied source is discarded and replaced by a safe canned reply
   8. the [n] citation markers are removed from the text, so the user reads plain prose; the sources are
      returned separately and shown under the answer (one row per document and page)
   9. persist the exchange (owner-scoped) only after success; return answer + citations built from the chunks
```

Every turn re-retrieves; earlier assistant replies are never treated as policy. A short message reuses the previous
question for the search only if it reads like a follow-up ("and sick leave?", "are you sure?"); a self-contained
question, or a greeting, is searched on its own.

### Model configuration

| Setting | Value | Why |
|---|---|---|
| Server flags | `-m <gguf> --alias gemma-4-e4b --host 127.0.0.1 --port 8081 -c 8192 -np 2 --jinja --offline --reasoning off --reasoning-budget 0` | `-c` is divided across slots: 4096 tokens each. `--alias` hides the model path from `/v1/models`. |
| Thinking | off: server `--reasoning off --reasoning-budget 0`, and per request `enable_thinking=false` plus `reasoning_budget_tokens=0` (`LLM_REASONING_BUDGET`) | Gemma 4 thinks by default and spends the token budget in `reasoning_content`, leaving `content` empty. `off` alone is not enough: with one prompt wording it still started "Thinking Process: ..." in 5 of 8 runs (0 of 8 with the budget set to 0), which showed up as 50-70 s waits and "unreadable response" errors. The live suite repeats short casual questions to guard against it. |
| Warm-up | `LLM_WARMUP=true` | At start-up the backend sends the static system prompt (1 token out) so the model's prompt cache is primed and the first real question does not pay ~20 s to re-read it |
| Output | JSON schema, strict | `intent`, `answerable`, `answer`, `sources` |
| `LLM_MAX_TOKENS` / timeout | 500 / 180 s | CPU generation is 11-15 tokens/s |
| Retrieval for chat | `CHAT_CONTEXT_CHUNKS=5`, 4500-character context budget | Measured: 17/18 key facts reach the context at k=5, 16/18 at k=3 or 4. Phase 2's `top_k=5`, threshold 0.20 and chunk sizes are unchanged. |

Compatibility results (CPU-only i5-1335U, 31.7 GB RAM): the build loads the model, serves chat completions and
JSON-schema output, and honours `--offline`. Startup to healthy is about 3 s; generation 11-15 tokens/s; prompt
processing 60-75 tokens/s; resident memory about 5.5 GB. A grounded answer takes roughly 8-30 s. The server holds
loopback connections only.

### API

All endpoints require the session cookie.

| Method and path | Purpose |
|---|---|
| `POST /api/chat` | `{message, conversation_id?}` -> `{conversation_id, message{content, citations[]}, outcome, prompt_version, request_id, latency_ms}`. Errors: 401, 403 retrieval denied, 404 foreign or unknown conversation, 422 bad input, 502/503/504 model bad response / unavailable / timeout |
| `POST /api/actions/confirm` | `{token, conversation_id}` -> `{request{id,type,status,summary,assigned_role}, message, already_submitted}`. Creates the request shown on a preview card, for the signed-in user only. Errors: 400 bad / expired / another user's token or a rule now failing, 401, 404 foreign conversation, 409 too many pending requests |
| `POST /api/actions/cancel` | `{token, conversation_id}` -> `{message}`. Discards a preview. |
| `GET /api/chat/status` | `{assistant_available}`: whether the model server answers its health check (nothing about the server's paths) |
| `GET /api/chat/conversations` | the caller's own conversations |
| `GET /api/chat/conversations/{id}` | one conversation with messages and citations (404 if not the caller's) |
| `DELETE /api/chat/conversations/{id}` | delete own conversation (204) |

`outcome` is one of `answered`, `no_evidence`, `unanswerable`, `off_topic`, `blocked`, `small_talk`, or, for requests
raised from the chat, `action_needs_info`, `action_preview` (the response then also carries an `action` card with a
signed `token`), `action_submitted`, `action_cancelled`. Responses carry an
`X-Request-ID` header, always generated by the server.

### Prompts

Prompts live outside the code: [config/prompts/system.v2.md](config/prompts/system.v2.md) (grounded system prompt) and
[config/prompts/messages.v2.yaml](config/prompts/messages.v2.yaml) (canned replies). `PROMPT_VERSION=v2` (the default)
selects the pair; a new version is a new pair of files, and `v1` is kept for comparison and rollback. v2 differs from
v1 in the writing style only: direct answer first, plain "you" language, short, only what was asked, and no document
names, page numbers or bracketed numbers in the sentences (sources are shown under the answer). The grounding,
injection and no-leak rules are identical. A random canary token is injected into the system prompt at start-up; if it
ever appears in a reply, the reply is blocked.

`routing.<version>.yaml` lists IT and HR keywords. It is used only to choose a more helpful "I can't answer that"
message: when the question clearly belongs to one team ("i need a mouse", "when is my salary credited"), the reply
names that team with its email and extension (`no_evidence_it`, `unanswerable_hr`, ...). A question that matches both
teams or neither gets the generic reply naming both. It never affects retrieval or what the model sees.

### Observability

Each chat request writes one `key=value` line (logger `nexora.chat`) with request id, user id, role, retrieval
duration, chunk count, top score, model duration, token counts, citation count and outcome. Model failures and
discarded answers are logged as warnings with the request id. Question text, prompts, document text, passwords and
tokens are never logged. Level: `LOG_LEVEL` (default INFO).

### Frontend

`frontend/` is a login page, one landing page per role and a shared chat page: conversation sidebar (a drawer on
mobile), citations under each answer, loading, error-with-retry and model-offline states. Model output is rendered as
plain text, never HTML. When you ask Buddy for a work from home, asset or software access request it asks for what
is missing and shows a request card with **Confirm** and **Cancel**; nothing is submitted until Confirm is pressed.

After sign-in the role returned by the server decides the landing page: EMPLOYEE `/employee/home` (onboarding progress,
checklist, your requests, meetings), HR `/hr` (onboarding progress table), IT `/it` (static welcome). `/chat` (Buddy) is open to every
role and linked from the header and each landing page. Opening another role's page redirects to your own. These route
guards are only navigation; the APIs still return 403 to the wrong role and document access is unchanged.

```powershell
cd frontend
npm run dev          # dev server, /api proxied to http://127.0.0.1:8000 (override with VITE_API_PROXY)
npm test             # Vitest
npm run typecheck
npm run build
```

## Phase 2 architecture

```
documents/ + manifest.yaml                   scripts/ingest_documents.py
        |                                            |
        v                                            v
 extractors.py --> chunking/fixed.py --> embeddings/service.py --> vectorstore/chroma_repository.py
 (PDF/DOCX/TXT)    (size + overlap)      (MiniLM, 384-d)           (persistent ChromaDB, cosine)
                                                                              ^
 POST /api/retrieval/search --> retrieval/vector.py --> access.py ------------+
 (session -> Principal)         embed query, filter,    where-filter + 2nd check
                                threshold, citations
```

| Layer | File | Responsibility |
|---|---|---|
| Extraction | `app/rag/ingestion/extractors.py` | Text per page; typed errors for empty / malformed / unsupported files |
| Manifest | `app/rag/ingestion/manifest.py` | Validated per-document access rules; blocks path traversal |
| Chunking | `app/rag/chunking/fixed.py` | Fixed size + overlap, page-aware, boundary-aware |
| Embeddings | `app/rag/embeddings/service.py` | Lazy model load, output validation, `EmbeddingError` |
| Vector store | `app/rag/vectorstore/chroma_repository.py` | The only code that touches ChromaDB |
| Pipeline | `app/rag/ingestion/pipeline.py` | extract, chunk, embed, store; idempotent |
| Access control | `app/rag/access.py` | Principals, where-filter, second check |
| Retrieval | `app/rag/retrieval/{base,vector}.py` | `Retriever` protocol + dense retriever |
| API | `app/api/retrieval.py` | Thin routes; identity from session only |

Retrieval is behind the `Retriever` protocol so keyword, hybrid (RRF) and reranking retrievers can be added
without touching the API.

### Document storage

```
backend/data/documents/
    manifest.yaml                 access rules + version per document (edit this)
    company-handbook.pdf  leave-policy.pdf  employee-onboarding-guide.pdf
    it-policy.docx  asset-policy.docx  hr-policy.docx
    work-from-home-policy.txt  it-security-runbook.txt
backend/data/chroma/              persistent ChromaDB store (git-ignored)
```

`scripts/generate_sample_documents.py` regenerates the fictional PDFs/DOCX/TXT from `scripts/sample_content.py`.
To add a document: drop the file in `documents/`, add an entry to `manifest.yaml`, run the ingest script.

```yaml
- file: leave-policy.pdf
  name: Leave Policy
  department: Human Resources          # Human Resources | Information Technology | Engineering | Administration
  allowed_roles: [EMPLOYEE, HR, IT]    # who may retrieve it
  version: "3.0"                       # bump when content changes
```

Access in the sample set: six general documents (all roles), **HR Policy** (HR only: salary bands, disciplinary
procedure) and **IT Security Operations Runbook** (IT only: break-glass and MFA-reset procedures).

### ChromaDB configuration

Persistent client at `CHROMA_DIR`, collection `CHROMA_COLLECTION`, cosine distance (HNSW), telemetry off.
Embeddings are supplied by us (`embedding_function=None`). The collection records its embedding model and refuses
to open under a different one. Chunk id: `<document_id>::<n>`. Per-chunk metadata: `document_id`,
`document_name`, `file_type`, `department`, `version`, `uploaded_at`, `chunk_index`, `page` (PDF only),
`fingerprint`, `allowed_roles` (informational) and one `acl_role_<ROLE>` boolean per permitted role.

### Embedding model

`all-MiniLM-L6-v2`, **384 dimensions**, CPU via `onnxruntime`, max 256 tokens per text (longer text is truncated
by the model). Initialised lazily on first use; failures raise `EmbeddingError`. Verify with
`python scripts/check_embeddings.py`.

### Chunking configuration

| Setting | Default | Notes |
|---|---|---|
| `CHUNK_SIZE` | 500 characters | Windows end at a paragraph, sentence or word boundary where possible |
| `CHUNK_OVERLAP` | 100 characters | Next window starts on a word boundary; must be `< CHUNK_SIZE` |

Chunks never span PDF pages, so page citations are exact. Measured on 16 questions over the sample documents:
800/150 gave 14/16 correct top-1 documents, **500/100 gave 16/16**, 400/80 gave 15/16, 300/60 gave 14/16.
That is a small sample; re-measure on your own questions. Changing either value re-indexes on the next ingest run.

### Ingesting documents

```powershell
python scripts/ingest_documents.py                   # new/changed documents only (idempotent)
python scripts/ingest_documents.py --force           # re-embed everything
python scripts/ingest_documents.py --only leave-policy
python scripts/ingest_documents.py --delete leave-policy
python scripts/ingest_documents.py --prune           # remove indexed documents no longer in the manifest
python scripts/ingest_documents.py --reset           # wipe the index first
```

A fingerprint (file bytes + name, department, roles, version, chunk settings, model) is stored on every chunk.
Unchanged documents are skipped, so repeated runs never duplicate. Changed documents are replaced wholesale;
if the new file is malformed the previously indexed version stays. One bad file never stops the others.

### Running retrieval

Sign in (`POST /api/auth/login`), then:

```http
POST /api/retrieval/search        {"query": "How many days of annual leave do I get?", "top_k": 5}
GET  /api/documents               documents the signed-in user may read
```

Each result: `text`, `score` (cosine similarity, higher is better), `distance`, and a `citation`
(`document_id`, `document_name`, `page` or null, `version`, `department`, `chunk_index`). Chunks scoring below
`SIMILARITY_THRESHOLD` (default 0.20) are dropped, so an irrelevant question returns an empty list.
Measured on the sample set: irrelevant questions scored at most 0.14 and relevant ones at least 0.22, a narrow gap
from a small sample, so treat 0.20 as a starting point.

## How role-based access works

1. The role comes from the **server-side session** (`get_current_user`). Request bodies, query strings,
   headers and extra cookies are never read for identity or permissions. Extra fields such as `role` are ignored.
2. Each document lists allowed roles in the manifest. Ingestion stores them on every chunk as boolean flags.
3. `build_where(principal)` turns the caller's identity into a Chroma filter applied **inside the vector query**.
   An unknown role raises `AccessDeniedError` (HTTP 403). It never falls back to an unfiltered query.
4. After the query, `is_authorized` re-checks every chunk and drops any that fail. A chunk without ACL flags is
   denied (fail closed). If this ever drops a chunk, it logs `ACCESS FILTER BREACH`, because that means the
   first filter failed.
5. Responses carry only safe citation fields: no file paths, ACL flags, fingerprints or upload times. Logs hold
   counts and the user id, never query text, chunk text or the names of withheld documents.

Department- or per-user permissions can be added later by emitting extra principal strings from
`Principal.acl_principals` and listing them in a document's ACL; retrieval and storage need no change.

Security note found by the tests: ChromaDB's `upsert` merges metadata, so a re-indexed chunk would keep an old
access flag after a role was removed from a document. The repository therefore deletes a document's chunks
before writing the new ones.

## Tests

```powershell
cd backend
.\.venv\Scripts\python.exe -m pytest                         # default suite (~2 minutes, real MiniLM, MOCKED Gemma)
.\.venv\Scripts\python.exe -m pytest tests/test_access_control.py
.\.venv\Scripts\python.exe -m pytest -m live tests/live      # LIVE: starts the real Gemma on port 8090 (~5 minutes)
cd ..\frontend; npm test
```

The default run excludes the `live` marker (`pytest.ini`). Mocked chat tests prove the pipeline and the security
rules deterministically; only the live tests prove the real model works. Live results are appended to
`backend/data/live_run.jsonl` (git-ignored). The live tests need `LocalAI/` and about 6 GB of free RAM.

| File | Covers |
|---|---|
| `test_auth.py` | Phase 1: login, sessions, hashing, role enforcement |
| `test_extractors.py` | PDF/DOCX/TXT extraction, empty / malformed / unsupported files |
| `test_chunking.py` | Size, overlap, page and metadata preservation |
| `test_embeddings.py` | Real model output, dimensions, init/runtime failure handling |
| `test_vectorstore.py` | Ingestion, duplicates, update, delete, persistence, manifest |
| `test_access_control.py` | Per-role access, leak attempts, forged identity, injection, defence in depth |
| `test_retrieval_quality.py` | Right document and page, citations exist on the cited page, irrelevant and empty cases |
| `test_llm_client.py` | LLM client against a mock transport (errors, timeouts, empty/invalid output), prompt loader, launcher validation |
| `test_chat_service.py` | Prompt assembly, history limits, citation validation, no-evidence / off-topic / blocked paths, no sensitive logging |
| `test_chat_api.py` | Auth, ownership of conversations, error mapping, request id, persistence only on success |
| `test_chat_security.py` | Injection in messages and documents, prompt reveal, HR/IT-only leakage, impersonation, other users' conversations, long and malicious input (against an adversarial fake model) |
| `test_logging_config.py` | Application logging setup |
| `test_smalltalk.py` | Greetings/thanks/goodbye/"what can you do" get canned replies without retrieval or the model; anything with a real question or an injection attempt does not |
| `test_actions_unit.py` | Work from home rules (past, weekend, all-hands Tuesday, first 30 days, unknown joining date), asset / software rules, the LangChain tools, the signed token, the routing gate, the date-grounding guard |
| `test_actions_api.py` | The whole request flow through the real endpoints with a MOCKED extractor: questions, preview, Confirm, Cancel, duplicates, expiry, tampering, another user's token, roles, policy re-check at Confirm, "yes" never submits, RAG untouched |
| `test_actions_extractor.py` | The LangChain extractor adapter (mocked chain): message conversion and error mapping |
| `tests/live/test_actions_live.py` | **Real Gemma**: a work from home request end to end, and policy questions still answered from the documents |
| `tests/live/test_gemma_live.py` | **Real Gemma** via `start_llm.ps1`: grounded answers and citations per role, refusal, leakage, injection, prompt reveal |

Tests use the real embedding model and a throw-away ChromaDB directory; the first run needs the model downloaded.

## Known limitations

- Retrieval is dense-only. A vague question ("What should I do on my first day?") can miss its answer chunk. This
  is recorded as a strict `xfail` test and is the target for hybrid search and reranking in a later phase.
- A question about something the documents do not cover can still return weakly related chunks above the
  threshold (for example, an employee asking about salary bands gets a 0.32-scoring benefits chunk). Measured
  scores of unsupported on-topic questions (0.25-0.50) overlap those of supported ones (0.22-0.76), so no score
  threshold separates them. Phase 3 relies on the model's `answerable` judgement plus backend citation checks.
- The backend can verify that a citation points at a chunk that was supplied, not that the answer's claim is
  actually supported by it. A confidently wrong answer that cites a real supplied chunk is not detectable.
- The small local model is slow on CPU (about 8-30 s per grounded answer, one request at a time per slot, two
  slots) and can give a vague answer when the fact is split across chunks. There is no streaming.
- Chat retrieval, like Phase 2, is dense-only, so the vague "first day" question still misses its chunk.
- The chat UI was verified by unit tests, a production build and scripted calls through the dev proxy, not by
  eye in a browser. There is no rate limiting on chat, and conversation history is never summarised.
- Isolation from the network is by `--offline`, a loopback-only bind and a connection check, not by a firewall.
- Scanned (image-only) PDFs are rejected as empty. There is no OCR.
- No upload endpoint: documents are ingested from the manifest by script.
- Chunks do not span PDF pages, so text that continues across a page break is split.
- Phase 1 has no login rate limiting.
