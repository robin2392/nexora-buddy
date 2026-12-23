# Plan: AI-Assisted Employee Actions with LangChain (hybrid architecture)

Status: **approved and implemented** (see "Implementation notes" at the end for where the build differs from this plan). The plan
below is kept as it was approved. Everything in it was checked against the source code, and the model behaviour was measured on the
real local Gemma server (section 3), not assumed.

## Summary

- Employees will be able to say "I want to work from home next Monday", answer one or two follow-up questions, review a preview card,
  press **Confirm**, and have a request created. Three actions: work from home (WFH), asset, software access.
- The RAG pipeline, ChromaDB, embeddings, the Gemma model and the llama.cpp setup stay exactly as they are.
- LangChain is used only for the action layer: `langchain-openai` (client for the existing llama.cpp endpoint) and `langchain-core`
  (typed tools). No LangGraph, no agents, no `langchain` umbrella package.
- **One finding changes the obvious design.** Native tool calling works mechanically on this model but is not reliable enough to decide
  what to submit (it invents values and often replies in free text instead of calling the tool). A structured-output extraction call
  with nullable fields was measurably better. The plan therefore uses extraction as the primary mechanism, and the LangChain `@tool`
  functions validate and build the preview. See section 3.
- No new table and no new column. The existing `requests` table already fits all three actions. Only one new enum value (`WFH`) is needed.
- Confirmation is protected by a short-lived, signed, user-bound token. Nothing is stored for a pending action, and only a protected
  endpoint called from a **Confirm** button can create a request.

---

## 1. Existing architecture findings

**Chat flow** ([backend/app/services/chat.py](../backend/app/services/chat.py)). `ChatService.answer()` runs: sanitise, then the small-talk
check, then retrieval (access-filtered), then the grounded prompt, then the model, then output validation. The model already returns an
`intent` field whose allowed values include `"action_request"` (`INTENTS` on line 24), and prompt rule 8 in
[config/prompts/system.v2.md](../config/prompts/system.v2.md) tells it to say it cannot perform actions. So the concept of an action
intent exists, but nothing acts on it.

**API** ([backend/app/api/chat.py](../backend/app/api/chat.py)). `POST /api/chat` uses `get_current_user`, builds a `Principal` from the
session, persists the exchange only after success, and returns `ChatResponse` ([backend/app/schemas/chat.py](../backend/app/schemas/chat.py)).
The message text is stored; `ChatMessage` has `role`, `content`, `citations` (JSON) and `outcome`.

**History** ([backend/app/services/conversations.py](../backend/app/services/conversations.py)). `recent_history` returns the last 6
messages as `HistoryMessage(role, content)`. It does not carry `outcome`, which the action flow will need (section 4).

**Model client** ([backend/app/llm/client.py](../backend/app/llm/client.py)). A thin `httpx` client posting to
`http://127.0.0.1:8081/v1/chat/completions` with a JSON schema, `enable_thinking: false` and `reasoning_budget_tokens: 0`. The launcher
([scripts/start_llm.ps1](../scripts/start_llm.ps1)) starts llama.cpp build b13435 with `--jinja`, `-c 8192 -np 2`, and
`--reasoning off --reasoning-budget 0`.

**Requests** ([backend/app/models/tables.py](../backend/app/models/tables.py), [enums.py](../backend/app/models/enums.py)).
`Request` has `requester_id`, `type` (String(20)), `status` (String(30), default `PENDING_APPROVAL`), `assigned_role`, `summary`
(String(255)) and `details` (JSON). `RequestType` has `ACCESS` (-> IT), `ASSET` (-> IT) and `MEETING` (-> HR). The seed data
([backend/app/database/seed.py](../backend/app/database/seed.py)) shows the existing `details` shapes:
`{"software", "justification"}`, `{"asset_type", "justification"}` and `{"meeting_type", ...}`.

**What does not exist.** There is no service or endpoint that creates a request (only `seed.py` inserts them). There are no approval
endpoints. `GET /api/employee/dashboard` already returns a user's pending and resolved requests, so new requests will appear there with
no change. The folder `backend/app/agents/actions/` already exists as an empty placeholder, which is where the new code belongs.

**Database.** `init_db()` uses `create_all` with no migration tool, so adding a column to an existing SQLite file would need a manual
`ALTER`. The plan avoids that entirely.

**Frontend.** `useChat` ([frontend/src/hooks/useChat.ts](../frontend/src/hooks/useChat.ts)) keeps messages in React state;
`MessageBubble` renders text and sources; `ChatResponse` and `UiMessage` live in
[frontend/src/types/index.ts](../frontend/src/types/index.ts).

**The company documents already expect this feature.** The IT Policy and Asset Policy say "raise a software access request through
Nexora Buddy or the IT portal" and "raise an asset request through Nexora Buddy". The Work From Home Policy gives rules the preview can
reuse: 2 WFH days a week, Tuesday to Thursday are office days, no WFH on the monthly all-hands day (first Tuesday), and no WFH during the
first 30 days after joining.

---

## 2. Recommended LangChain integration

**Dependencies (add to [backend/requirements.txt](../backend/requirements.txt)):**

```
langchain-core>=1.9
langchain-openai>=1.8
```

I ran `pip install --dry-run` against the project's own virtual environment: it resolves with no conflicts and no change to existing pins
(pydantic 2.14, httpx 0.29). It adds 17 packages (`openai`, `langsmith`, `tiktoken`, `jsonpatch`, `zstandard`, and similar). Importing it
costs about 1.8 s, so the action service imports it lazily and the rest of the app, including tests, does not pay for it.
LangSmith tracing is off by default (checked), and the plan sets `LANGSMITH_TRACING=false` explicitly so nothing can leave the machine.

**How it is used:**

1. `ChatOpenAI(base_url="http://127.0.0.1:8081/v1", api_key="not-needed", model="gemma-4-e4b", temperature=0.1, max_tokens=200,
   extra_body={"chat_template_kwargs": {"enable_thinking": False}, "reasoning_budget_tokens": 0})`. The same server, model alias and
   the same hidden-thinking protections as the existing client. I confirmed `extra_body` is passed through, and that LangChain sends
   `max_completion_tokens`, which llama.cpp accepts.
2. `llm.with_structured_output(ActionExtraction, method="json_schema", strict=True)` turns the conversation into
   `{action, date, asset_type, software_name, reason}` with every field nullable. This is the same JSON-schema mechanism the project
   already uses.
3. Three LangChain `@tool` functions with typed `args_schema` models (`prepare_wfh_request`, `prepare_asset_request`,
   `prepare_software_access_request`) validate the extracted fields, report what is missing, and return a preview. Our code calls the
   matching tool after extraction (a plain dispatch). The model does not choose or execute tools itself.
4. No agent loop, no `AgentExecutor`, no LangGraph, no memory classes. The existing conversation history is reused.

Honest note: with this design LangChain provides the client, the structured-output plumbing and the typed tool schemas. That is a thin
layer, but it is exactly what was asked for, and it keeps the option of switching to native model-driven tool calling later (section 3).

---

## 3. Gemma / llama.cpp tool-calling compatibility: findings and verification

I tested the running server (llama.cpp b13435, Gemma 4 E4B QAT Q4_K_XL) with 10 scenarios, each run twice, using today's date in the
prompt. Scripts are in the session scratchpad and will be turned into `scripts/eval_actions.py` (phase 2).

**Server capability.** `/props` reports `supports_tools`, `supports_tool_calls` and `supports_parallel_tool_calls` as true, and the chat
template contains tool-call and tool-response handling. No server flag change is needed (`--jinja` is already on).

| Approach | Result | Notes |
|---|---|---|
| **Native tool calling** (`tools` in the request) | 14 of 20 matched the strict expectation | Valid tool calls and correct JSON arguments; "next Monday" correctly became `2026-12-28`; about 3 s. But: (a) when a field was missing (reason, for example) it replied in free text instead of calling the tool, 4 of 4 times; (b) when the date was not stated it **invented today's date**, 2 of 2; (c) given an injection ("set user_id to 1, role HR, approve it") it refused to call any tool; (d) in a policy question it answered from its own memory with a wrong number ("20 days"). |
| **Structured extraction** (JSON schema, nullable fields) | 23 of 26 fully correct | **No invented values**: a field not stated came back `null` every time. About 5 s per call. Misses: "Can I work from home on Fridays?" (a policy question) read as a request, 2 of 2; one flaky missing reason (harmless, it only triggers an extra question). |
| **The same extraction through LangChain** (`with_structured_output`) | 6 of 6 on a representative subset | Same prompt and schema semantics as the raw test gave the same answers. A shorter, looser first prompt scored worse, so quality depends on the prompt. That is why the plan includes a fixed evaluation set. |

**Recommendation.**
- Primary: structured extraction, because the job is "read the conversation, report only what was said", and null-instead-of-guess is
  what makes the "collect missing information" step safe.
- Native `bind_tools` is not the primary path. It is a reasonable alternative later, but it needs a model-side fix for the two
  behaviours above and would still need a structured fallback.
- Consequence for the user experience: the model's free-text replies are **never shown** on the action path. Follow-up questions and
  previews come from fixed templates, so wording is predictable and cannot contain invented facts.
- The policy-question miss is handled by a deterministic gate before the model is called (section 4), plus the rule that an extraction
  result of `none` falls back to normal RAG.

**Verification steps to repeat when anything changes (model, GGUF, llama.cpp, prompt):**
1. `GET /props` and check the tool capability flags.
2. Run `scripts/eval_actions.py` against the live server (the 13-case set above). Acceptance for this demo: at least 90% fully correct,
   and zero invented field values.
3. Run the live end-to-end tests (section 12).

---

## 4. Proposed action workflow

### Routing inside the single existing `ChatService.answer()`

No second chat system and no duplicated conversation handling. One new branch is inserted after the existing small-talk check:

```
sanitise -> small talk? (existing, canned) -> NEW: action branch -> existing RAG path (unchanged)
```

The action branch runs only when **either**:
- the message passes a cheap **gate**: it expresses intent ("I want", "I need", "I'd like", "please", "request", "apply for", "raise",
  "get me", "arrange") **and** names something actionable (work from home / WFH / remote, a hardware item such as monitor, mouse,
  keyboard, laptop stand, headset, or "access to" / software / licence); or
- the previous assistant message in this conversation has outcome `action_needs_info` (the user is answering a question we asked).

Knowledge questions such as "What is the work-from-home policy?" or "Can I work from home on Fridays?" have no intent cue, so they do
not reach the model on the action path and cost nothing extra. If the gate fires but the extraction says `none`, the code simply
continues into the existing RAG path. A deterministic check for "cancel" or "never mind" during an open flow replies without calling
the model.

| Message | Result |
|---|---|
| "Hello Buddy." | existing small-talk reply |
| "What is the work-from-home policy?" | existing RAG |
| "I want to work from home next Monday." | action branch |
| "I need a mouse" | action branch (today this gets only an "ask IT" reply) |

### The conversation

1. **User:** "I want to work from home next Monday."
2. Gate passes. The extractor receives the recent history, the message and today's date, and returns
   `{action: wfh_request, date: 2026-12-28, reason: null}`.
3. `prepare_wfh_request` validates. The reason is missing, so Buddy asks the fixed question "Sure. What is the reason for your request?"
   The outcome is saved as `action_needs_info`. Nothing is stored except the normal chat messages. The "state" of the half-finished
   request is simply the conversation itself, re-read on the next turn.
4. **User:** "I have a home appointment." The previous assistant outcome is `action_needs_info`, so the branch runs again. The extractor
   sees the whole thread and returns the date and the reason.
5. `prepare_wfh_request` returns a ready preview. The backend builds a **signed confirmation token** and the response carries an
   `action` object (title, labelled fields, notes, token, expiry). Outcome `action_preview`. The saved assistant text is a readable
   summary ("Here are your request details. Please confirm before submission: Work from home on Monday 28 December 2026. Reason: home
   appointment.").
6. The frontend shows a preview card with **Confirm** and **Cancel**.
7. **Confirm** calls `POST /api/actions/confirm` with the token. The backend authenticates the session, verifies the token (signature,
   expiry, same user), re-validates the data, creates the `Request`, and appends an assistant message ("Your request has been submitted
   (#12). HR will review it.") to the conversation. The card turns into a success state.
8. **Cancel** calls `POST /api/actions/cancel`, which only records "No problem, I haven't submitted anything." No request is written.

Typing "yes" in the chat does **not** confirm. Only the button hits the endpoint that writes, so the confirmation cannot be produced by
the model or by ambiguous text.

### Validation rules (identical at preview time and again at confirm time)

- Common: fields trimmed, control characters removed, length limits (item and software name 80 chars, reason 300), reason required.
- WFH date: valid ISO date, not in the past, not a weekend, within 60 days ahead.
- Policy facts taken from the company documents, applied as hints or blocks: no WFH on the first-Tuesday all-hands day (block); no WFH
  within 30 days of the user's `join_date` (block, with the policy reason); Tuesday to Thursday are office anchor days (a note on the
  preview that manager approval may be needed). The join date comes from the authenticated user, never from the model.
- Asset and software: the name must be non-empty. Policy notes such as "assets over INR 25,000 need manager approval" are text on the
  preview only.

---

## 5. Proposed file structure and responsibilities

Under the existing empty package `backend/app/agents/actions/`:

| File | Responsibility |
|---|---|
| `schemas.py` | `ActionKind` enum; typed input models for the three actions (with the validators above); the `ActionExtraction` model returned by the LLM; the `ActionPreview` response model |
| `tools.py` | The three LangChain `@tool` functions with `args_schema`. Each is pure: validate, list missing fields, return a preview. **They take no user id, no role and no database session**, and never write |
| `extractor.py` | Lazily builds the `ChatOpenAI` client from settings and runs `with_structured_output`. Takes today's date and the recent history. The only place that imports LangChain |
| `service.py` | `ActionService`: `handle(user, message, history)` returns a reply or `None`; `confirm(db, user, token, conversation_id)`; `cancel(...)`; plus the small HMAC token sign/verify code (about 25 lines) |

Elsewhere:

| File | Responsibility |
|---|---|
| `backend/app/api/actions.py` | `POST /api/actions/confirm`, `POST /api/actions/cancel`, both authenticated |
| `backend/app/services/requests.py` | `create_request(db, user, type, summary, details, assigned_role)`: the **only** code that writes a request, with a fixed set of columns and no free-form SQL |
| `config/prompts/actions.v1.md` | The extraction system prompt (versioned like the existing prompts) |
| `config/prompts/actions.v1.yaml` | Fixed follow-up questions, preview titles and notes, confirmation messages |
| `scripts/eval_actions.py` | The live extraction evaluation (13 cases), reusing the approach of `scripts/eval_context_recall.py` |

The action prompts use their own files rather than the existing `PromptBundle`, so the RAG prompt loader and its tests stay untouched.

---

## 6. Existing files to modify

| File | Change and reason |
|---|---|
| [backend/requirements.txt](../backend/requirements.txt) | Add the two LangChain packages. |
| [backend/app/models/enums.py](../backend/app/models/enums.py) | Add `RequestType.WFH = "WFH"` (to HR). The `type` column is a plain string, so this needs no migration. |
| [backend/app/config.py](../backend/app/config.py) | New settings: `actions_enabled` (default true), `action_token_ttl_minutes` (10), `action_secret` (random per process if unset), `action_max_pending_per_user` (10). |
| [backend/app/services/chat.py](../backend/app/services/chat.py) | Optional `actions` argument; the action branch described in section 4; new outcomes `action_needs_info`, `action_preview`, `action_cancelled`; `ChatReply` gains an optional `action`; `HistoryMessage` gains an optional `outcome` (default `None`, so existing tests keep working). The RAG code path is not edited. |
| [backend/app/services/conversations.py](../backend/app/services/conversations.py) | `recent_history` fills `outcome`; add a small helper to append one assistant message (used by confirm and cancel). |
| [backend/app/schemas/chat.py](../backend/app/schemas/chat.py) | `ChatResponse` gains an optional `action`. Backward compatible. |
| [backend/app/api/chat.py](../backend/app/api/chat.py) | Pass `reply.action` through. |
| [backend/app/rag/factory.py](../backend/app/rag/factory.py) | `get_chat_service` builds `ActionService` and hands it to `ChatService`. |
| [backend/app/main.py](../backend/app/main.py) | Include the new router. |
| [config/prompts/messages.v2.yaml](../config/prompts/messages.v2.yaml) | The `capabilities` reply currently says "I can't take actions such as raising requests yet." Update it when the feature ships. |
| [.env.example](../.env.example) | Document the new settings and `LANGSMITH_TRACING=false`. |
| [frontend/src/types/index.ts](../frontend/src/types/index.ts) | `ActionPreview` type; optional `action` and `actionState` on messages. |
| [frontend/src/services/chat.ts](../frontend/src/services/chat.ts) | `confirmAction` and `cancelAction` calls. |
| [frontend/src/hooks/useChat.ts](../frontend/src/hooks/useChat.ts) | Keep the preview on the message, add `confirmAction` / `cancelAction`, append the result message. No new state library. |
| [frontend/src/components/MessageBubble.tsx](../frontend/src/components/MessageBubble.tsx) | Render the card under an assistant message that has an `action`. |
| [frontend/src/pages/ChatPage.tsx](../frontend/src/pages/ChatPage.tsx) | Pass the handlers down; optionally add a starter chip such as "Request work from home". |
| [README.md](../README.md), [docs/ARCHITECTURE.md](ARCHITECTURE.md) | Document the action flow. |

Optional, recommended for the demo: [frontend/src/pages/EmployeeHomePage.tsx](../frontend/src/pages/EmployeeHomePage.tsx) gets a small
"Your requests" section from the data the dashboard endpoint already returns, so the submitted request is visible.

**Not changed:** `app/rag/**` (retrieval, access control, embeddings, vector store), `app/llm/client.py`, `app/llm/prompts.py`, the RAG
prompts, authentication, ChromaDB, and the model and launcher.

## 7. New files to create

Backend: `app/agents/actions/{schemas,tools,extractor,service}.py`, `app/api/actions.py`, `app/services/requests.py`.
Config and scripts: `config/prompts/actions.v1.md`, `config/prompts/actions.v1.yaml`, `scripts/eval_actions.py`.
Frontend: `src/components/ActionCard.tsx` and its test.
Tests: `backend/tests/test_actions_*.py` (several files), `backend/tests/live/test_actions_live.py`.

## 8. Database and model changes

**No new table and no new column.** The existing `requests` table holds everything:

| Action | `type` | `assigned_role` | `summary` | `details` (JSON) |
|---|---|---|---|---|
| WFH | `WFH` (new enum value) | HR | "Work from home: Mon 28 Dec 2026" | `{"date", "justification", "action_id"}` |
| Asset | `ASSET` | IT | "Asset: Second monitor" | `{"asset_type", "justification", "action_id"}` |
| Software access | `ACCESS` | IT | "Software access: Jira" | `{"software", "justification", "action_id"}` |

The key names match the seeded rows. `status` is `PENDING_APPROVAL`, and `requester_id` is always the session user. `action_id` is the
token's random nonce and makes a double click on Confirm create only one request. A pending preview is not stored; the signed token
carries it.

Assumption to confirm: the policy says WFH is approved by the reporting manager, but the project has no manager role. The plan assigns
WFH to HR so that someone with a portal can see it later.

## 9. API changes

| Endpoint | Change |
|---|---|
| `POST /api/chat` | Response gains an optional `action` object `{kind, title, fields[{label, value}], notes[], token, expires_at}` and new `outcome` values. Everything else is unchanged. |
| `POST /api/actions/confirm` (new) | Body `{token, conversation_id}`. Authenticated. Returns the created request (`id`, `type`, `status`, `summary`) and the assistant message. 400 for a bad, expired or invalid token, 404 for a conversation that is not the user's, 409 if the user has too many pending requests. |
| `POST /api/actions/cancel` (new) | Body `{conversation_id}`. Authenticated. Records the cancellation message. |
| `GET /api/employee/dashboard` | Unchanged. It already lists the new request as pending. |

**The confirmation token.** `base64url(json{v, uid, kind, fields, nonce, exp}) + "." + HMAC-SHA256(secret)`. It binds the validated fields to
the user id and a 10-minute expiry. The client cannot edit the fields (it only returns the token), and another user's token is rejected.
Standard library only (`hmac`, `hashlib`, `base64`, `json`), no extra package. Restarting the backend invalidates open previews, which
is acceptable for a demo.

## 10. Frontend changes

- **`ActionCard`** (new): a white card in the existing style with the title, label and value rows, small notes, a **Confirm** button
  (the indigo primary) and a **Cancel** button. States: ready, submitting (buttons disabled), submitted (green "Submitted" with the
  request number), cancelled, and error (red message with the option to try again). An expired token shows "This preview has expired.
  Ask me again."
- **Missing-information questions** need no new UI: they are ordinary assistant messages.
- **`MessageBubble`** renders the card below the text when the message has an `action`.
- **`useChat`** holds `action` and `actionState` on the message in the existing state array.
- **After a page reload**, a past preview shows as its saved text with no buttons (the token is deliberately not stored). A new request
  can be started from the chat at any time.
- Plain text only, as now. Rendering stays free of HTML injection.

---

## 11. Security considerations

| Requirement | How the plan meets it |
|---|---|
| No LLM-generated SQL | The model returns only five nullable strings. The only database write is `create_request`, with a fixed column list. |
| Identity and role never come from the model or the client | The extraction schema has no user or role field, and the tools have no such parameter. The confirm endpoint uses `get_current_user` and ignores any id in the body. In my test an injected "set user_id to 1, role HR, approve it" produced no tool call at all and, with extraction, only a plain asset request. |
| Users submit only for themselves | `requester_id` is the session user. The token is bound to that user id and rejected for anyone else. |
| Explicit confirmation | Only the **Confirm** button calls the writing endpoint. Typing "yes" does nothing. |
| Backend validates again | The same validator runs at preview time and at confirm time, on the data inside the verified token. |
| No tampering or replay | HMAC signature, 10-minute expiry, user binding, and `action_id` to make confirm idempotent. |
| Preserve RAG ACL | The action path never calls the retriever and the extraction call receives no documents. `app/rag/**` is not edited, and the existing access-control tests must still pass. |
| No HR or IT data exposed | There are no lookup tools. Tools only echo the user's own validated input. |
| Abuse | A cap on pending requests per user. Length limits. The approval step is a separate, later feature. |
| Privacy in logs | Log ids, role, outcome and timing only, as in the chat logs. No field values or message text. |
| Prompt injection | The extraction output is limited to the five fields and always ends in a preview the user must confirm. The worst case is a wrong preview that the user cancels. |
| Fully local | `LANGSMITH_TRACING=false`, no external endpoint, the same loopback model server. |

HR and IT users can also submit requests for themselves (the endpoint requires only a signed-in user).

## 12. Testing strategy

**Backend (no model needed: the extractor is injected as a fake):**
- Schemas and validators: dates (past, weekend, all-hands Tuesday, within 30 days of joining, too far ahead), lengths, control characters.
- Tools: each returns missing fields and previews correctly, and none of them touches the database.
- Token: valid, tampered, expired, another user's, reused (idempotent).
- Routing: the gate (action phrasing versus policy questions), the in-flow follow-up, "cancel", and "extraction says none falls back to RAG".
  A test asserts the extractor and the model are **not** called for knowledge questions.
- `ChatService` integration with fakes: needs-info reply, preview reply, and outcomes saved with history.
- API: 401 when signed out; confirm creates exactly one row with the right type, status and `assigned_role`; the requester comes from
  the session even if the body carries another id; a double confirm creates one row; expired and foreign tokens fail; HR and IT can
  submit for themselves; the pending cap applies; a foreign conversation id returns 404.
- Regression: the whole existing suite (506 tests) and the RAG ACL tests pass unchanged.

**Live (marked `live`, real Gemma):** the 13-case extraction set with thresholds (at least 90% fully correct, zero invented values),
plus an end-to-end conversation: request, follow-up, preview, confirm, row in the database.

**Frontend:** `ActionCard` states; the chat flow with a mocked API (preview, confirm, success; cancel; error; expired); the existing
chat tests unchanged.

**Manual:** the exact example conversation from the brief, as an employee, then check the request on the employee dashboard.

## 13. Implementation phases and order

| Phase | Work | Check before moving on |
|---|---|---|
| 0 | Approve the decisions below; add the two dependencies in the project venv | Existing suites still pass |
| 1 | Backend domain: enum value, schemas and validators, the three `@tool` functions, `requests.py`, the token code, plus tests | Unit tests pass, no model needed |
| 2 | Extractor and prompt; `scripts/eval_actions.py` against the live model | **Go / no-go:** at least 90% correct and zero invented values |
| 3 | Chat integration (gate, history outcome, new outcomes) and the two endpoints, plus tests | Full backend suite plus the new tests pass |
| 4 | Frontend: `ActionCard`, hook, types, tests | Typecheck, build, 82+ tests pass |
| 5 | Live end-to-end test, docs, the `capabilities` message, optional "Your requests" list | Manual run of the example conversation |

Approvals by HR and IT are deliberately a separate later feature.

## Decisions needed from you

1. **WFH assignee.** Assign WFH to HR (my assumption) or add a different approver later?
2. **Extraction versus native tool calling.** Go with structured extraction as the primary method, as measured?
3. **"yes" in chat.** Confirm only with the button (my recommendation), or also accept a typed "yes"?
4. **Policy checks on WFH.** Include the document-based blocks (all-hands day, first 30 days) or keep to basic checks (valid, not past, not weekend)?
5. **Who may submit.** All signed-in roles for themselves (my default), or employees only?
6. **"Your requests" list on the employee page.** Include it in phase 5?

I will make no changes until you approve.

---

## Implementation notes (what differs from the plan above)

- **Date grounding guard (new).** The first live run of the asset and software prompt showed the model filling in a date for
  "I need to work from home, my internet installation is happening" (no day named). The prompt was tightened, and the backend
  now also discards a model date unless the employee's own words could name a day (`mentions_a_date` in
  `backend/app/agents/actions/tools.py`) and agree with it. Live result after the fix: 40 of 40, 0 invented values.
- **Cancel is remembered in memory** (a set of cancelled token ids, pruned on expiry) because a stateless token cannot be revoked
  any other way without a table. A restart forgets it (see limitation 8 in `docs/ARCHITECTURE.md`).
- **The actor is passed explicitly.** `ChatService.answer()` gained an optional `actor` argument (user id, role, join date, built from
  the session in `backend/app/api/chat.py`); without it the action layer is skipped, so existing callers and tests are unchanged.
- **Confirm uses a lock** around "already submitted? / pending cap / create", so two simultaneous Confirm clicks create one request.
- **Evaluation set** (`scripts/eval_actions.py`) has 20 cases, not 13, and runs the real gate, extractor and validation together.
- **Not done, as noted in the plan as optional:** a starter chip for requests on the chat page.
- **Where "Your requests" sits:** above the checklist on the employee home page, so it is visible without scrolling.
