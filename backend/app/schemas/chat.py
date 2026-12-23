from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field, model_validator

from app.services.answer_text import clean_answer


class ChatRequest(BaseModel):
    # Only `message` and `conversation_id` are read. Identity, role and permissions come from the session;
    # any such fields a client adds are ignored.
    message: str = Field(min_length=1, max_length=4000)
    conversation_id: str | None = Field(default=None, pattern=r"^[0-9a-f]{32}$")


class CitationOut(BaseModel):
    ref: int
    document_id: str
    document_name: str
    page: int | None
    version: str
    chunk_index: int
    snippet: str


class MessageOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    role: str
    content: str
    citations: list[CitationOut]
    created_at: datetime

    @model_validator(mode="after")
    def _no_citation_markers_in_assistant_text(self):
        # Replies stored before markers were stripped at write time still read cleanly. Idempotent.
        if self.role == "assistant":
            self.content = clean_answer(self.content)
        return self


class ActionFieldOut(BaseModel):
    label: str
    value: str


class ActionPreviewOut(BaseModel):
    """A request waiting for the user's Confirm. `token` is the only thing the browser sends back."""

    kind: str
    title: str
    intro: str
    fields: list[ActionFieldOut]
    notes: list[str]
    token: str
    expires_at: str


class ChatResponse(BaseModel):
    conversation_id: str
    message: MessageOut
    outcome: str
    prompt_version: str
    request_id: str
    latency_ms: int
    action: ActionPreviewOut | None = None


class ConversationSummary(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    title: str
    updated_at: datetime


class ConversationDetail(BaseModel):
    id: str
    title: str
    messages: list[MessageOut]


class ChatStatus(BaseModel):
    assistant_available: bool
