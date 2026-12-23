"""Plain data types shared by the action layer. No LangChain import here, so the rest of the app stays light."""
from dataclasses import dataclass, field
from datetime import date
from enum import StrEnum
from typing import Literal, Optional

from pydantic import BaseModel


class ActionKind(StrEnum):
    WFH = "wfh_request"
    ASSET = "asset_request"
    SOFTWARE = "software_access_request"


class ActionExtraction(BaseModel):
    """What the model is allowed to say about a message. Every field is required but nullable, so the model is
    told to answer null instead of guessing. There is deliberately no user, role or approval field."""

    action: Literal["wfh_request", "asset_request", "software_access_request", "none"]
    date: Optional[str]
    asset_type: Optional[str]
    software_name: Optional[str]
    reason: Optional[str]


@dataclass(frozen=True)
class ActionActor:
    """The signed-in user, built by the API from the session. The model never sees or supplies any of this."""

    user_id: int
    role: str
    join_date: date | None

    @classmethod
    def from_user(cls, user) -> "ActionActor":
        return cls(user_id=user.id, role=str(user.role), join_date=getattr(user, "join_date", None))


@dataclass(frozen=True)
class PreviewField:
    label: str
    value: str


@dataclass(frozen=True)
class ActionPreview:
    kind: str
    title: str
    intro: str
    fields: list[PreviewField]
    notes: list[str]
    token: str
    expires_at: str  # ISO 8601, UTC


@dataclass
class ActionReply:
    text: str
    outcome: str  # an Outcome value; kept as a string so this module does not import the chat service
    preview: ActionPreview | None = None
    missing: list[str] = field(default_factory=list)
