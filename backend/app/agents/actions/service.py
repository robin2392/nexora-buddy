"""Action orchestration: decide whether a chat message is an action request, collect what is missing, build the
preview, and (only on an explicit Confirm) create the request.

Nothing here lets the model act. The model only fills nullable fields; the deterministic tools validate them; the
user's identity and the dates come from the backend; a request is created only by `confirm`, called from the
protected endpoint with a signed token the preview produced.
"""
import re
import secrets
import threading
import time
from collections.abc import Callable
from dataclasses import dataclass
from datetime import date, datetime, timezone
from pathlib import Path
from typing import Protocol

import yaml
from sqlalchemy.orm import Session

from app.agents.actions import token as tokens
from app.agents.actions.schemas import (ActionActor, ActionExtraction, ActionKind, ActionPreview, ActionReply,
                                        PreviewField)
from app.agents.actions.tools import (ToolContext, build_tools, date_conflicts_with_text, mentions_a_date,
                                      parse_iso_date, pretty_date)
from app.models import Request, RequestType, Role, User
from app.services import requests as request_service

NEEDS_INFO = "action_needs_info"
PREVIEW = "action_preview"
CANCELLED = "action_cancelled"
SUBMITTED = "action_submitted"


class ActionError(Exception):
    """A confirm that cannot proceed. `status` is the HTTP status; the message is safe to show."""

    def __init__(self, message: str, status: int = 400) -> None:
        super().__init__(message)
        self.status = status


class Extractor(Protocol):
    def extract(self, thread: list[tuple[str, str]], today: date) -> ActionExtraction: ...


# ------------------------------------------------------------------ per-action facts (one entry per supported action)
@dataclass(frozen=True)
class KindSpec:
    request_type: str
    assigned_role: str
    args: tuple[str, ...]        # the extraction fields this action uses (also the tool's arguments)
    ask_order: tuple[str, ...]   # which missing field to ask about first
    summary: Callable[[dict], str]
    details: Callable[[dict], dict]
    preview_fields: Callable[[dict], list[PreviewField]]


def _wfh_day(fields: dict) -> date:
    return date.fromisoformat(fields["date"])


KINDS: dict[str, KindSpec] = {
    ActionKind.WFH.value: KindSpec(
        request_type=RequestType.WFH.value, assigned_role=Role.HR.value, args=("date", "reason"),
        ask_order=("date", "reason"),
        summary=lambda f: f"Work from home: {_wfh_day(f):%a} {_wfh_day(f).day} {_wfh_day(f):%b %Y}",
        details=lambda f: {"date": f["date"], "justification": f["reason"]},
        preview_fields=lambda f: [PreviewField("Request", "Work from home"),
                                  PreviewField("Date", pretty_date(_wfh_day(f))),
                                  PreviewField("Reason", f["reason"]),
                                  PreviewField("Goes to", "HR (for review)")],
    ),
    ActionKind.ASSET.value: KindSpec(
        request_type=RequestType.ASSET.value, assigned_role=Role.IT.value, args=("asset_type", "reason"),
        ask_order=("asset_type", "reason"),
        summary=lambda f: f"Asset: {f['asset_type']}",
        details=lambda f: {"asset_type": f["asset_type"], "justification": f["reason"]},
        preview_fields=lambda f: [PreviewField("Request", "Asset request"), PreviewField("Item", f["asset_type"]),
                                  PreviewField("Reason", f["reason"]), PreviewField("Goes to", "IT team (for review)")],
    ),
    ActionKind.SOFTWARE.value: KindSpec(
        request_type=RequestType.ACCESS.value, assigned_role=Role.IT.value, args=("software_name", "reason"),
        ask_order=("software_name", "reason"),
        summary=lambda f: f"Software access: {f['software_name']}",
        details=lambda f: {"software": f["software_name"], "justification": f["reason"]},
        preview_fields=lambda f: [PreviewField("Request", "Software access"), PreviewField("Software", f["software_name"]),
                                  PreviewField("Reason", f["reason"]), PreviewField("Goes to", "IT team (for review)")],
    ),
}

# ------------------------------------------------------------------ routing gate (deterministic, runs before any model call)
_CUE = re.compile(
    r"\b(i\s+(?:want|need|would\s+like|wish|am\s+requesting|'d\s+like)|i'd\s+like|i\s+would\s+like|"
    r"can\s+i\s+(?:get|have)|could\s+i\s+(?:get|have)|may\s+i\s+(?:get|have)|please|request(?:ing)?|apply(?:ing)?\s+for|"
    r"raise|arrange|set\s+me\s+up|give\s+me|get\s+me|submit|book)\b", re.IGNORECASE)
_NOUNS = {
    ActionKind.WFH.value: re.compile(r"\b(wfh|work(?:ing)?\s+from\s+home|work\s+remotely|remote\s+work)\b", re.IGNORECASE),
    ActionKind.ASSET.value: re.compile(
        r"\b(laptop|monitor|screen|keyboard|mouse|headset|headphones|webcam|docking\s+station|laptop\s+stand|charger|"
        r"adapter|equipment|hardware|asset|usb\s+(?:drive|hub|stick))s?\b", re.IGNORECASE),
    ActionKind.SOFTWARE.value: re.compile(r"\b(access\s+to|software|licen[cs]es?|subscription)\b", re.IGNORECASE),
}
# Questions about policy start like questions; they are knowledge questions even when they mention a cue word.
_QUESTION_START = re.compile(r"^\W*(what|how|why|when|where|who|whom|which|is|are|does|do|am|tell\s+me|explain)\b",
                             re.IGNORECASE)
_WANTS_INFO = re.compile(r"\bi\s+(?:want|need|would\s+like|'d\s+like)\s+to\s+(?:know|understand|learn|find\s+out)\b",
                         re.IGNORECASE)
_CANCEL = re.compile(r"^\W*(?:please\s+)?(?:cancel|never\s*mind|forget\s+(?:it|that)|stop|abort|no\s+thanks?|leave\s+it|"
                     r"drop\s+it)(?:\s+(?:it|that|this|the\s+request|my\s+request))?\W*$", re.IGNORECASE)
_YES = re.compile(r"^\W*(?:yes|yep|yeah|y|ok|okay|sure|confirm(?:ed)?|submit(?:\s+it)?|go\s+ahead|do\s+it|please\s+do|"
                  r"proceed|approve(?:\s+it)?|send\s+it|looks\s+good|that'?s\s+(?:right|correct)|correct)\W*$",
                  re.IGNORECASE)


def looks_like_action(message: str) -> bool:
    """True only for a first-person request that names something actionable. Policy questions stay with RAG."""
    if _QUESTION_START.match(message) or _WANTS_INFO.search(message):
        return False
    return bool(_CUE.search(message)) and any(rx.search(message) for rx in _NOUNS.values())


# ------------------------------------------------------------------ config
@dataclass(frozen=True)
class ActionsConfig:
    system_template: str
    texts: dict


_REQUIRED_TEXT = ("questions", "preview_intro", "preview_hint", "confirm_reminder", "cancelled", "submitted",
                  "already_submitted", "titles", "what", "teams")


def load_actions_config(prompts_dir: str | Path, version: str = "v1") -> ActionsConfig:
    base = Path(prompts_dir)
    system = (base / f"actions.{version}.md").read_text(encoding="utf-8")
    texts = yaml.safe_load((base / f"actions.{version}.yaml").read_text(encoding="utf-8")) or {}
    missing = [k for k in _REQUIRED_TEXT if k not in texts]
    if missing:
        raise ValueError(f"actions.{version}.yaml is missing: {', '.join(missing)}")
    return ActionsConfig(system_template=system, texts=texts)


# ------------------------------------------------------------------ service
class ActionService:
    def __init__(self, extractor: Extractor, config: ActionsConfig, *, secret: str, ttl_seconds: int = 600,
                 max_pending: int = 10, today: Callable[[], date] = date.today,
                 now: Callable[[], float] = time.time) -> None:
        if not secret:
            raise ValueError("ActionService needs a signing secret")
        self.extractor, self.config, self._secret = extractor, config, secret
        self.ttl_seconds, self.max_pending = ttl_seconds, max_pending
        self._today, self._now = today, now
        self._lock = threading.Lock()
        self._cancelled: dict[str, float] = {}   # nonce -> expiry; a cancelled preview can no longer be confirmed

    # -------------------------------------------------------------- chat side
    def handle(self, actor: ActionActor, message: str, history: list) -> ActionReply | None:
        """A reply when this message belongs to the action flow, else None (the normal RAG path continues)."""
        last = history[-1] if history else None
        last_outcome = getattr(last, "outcome", None) if last is not None and last.role == "assistant" else None
        open_flow = last_outcome == NEEDS_INFO

        if last_outcome == PREVIEW and _YES.match(message):
            # Typing "yes" never submits. Only the Confirm button does.
            return ActionReply(self.config.texts["confirm_reminder"], PREVIEW)
        if open_flow and _CANCEL.match(message):
            return ActionReply(self.config.texts["cancelled"], CANCELLED)
        if not (open_flow or looks_like_action(message)):
            return None

        thread = self._thread(history, message)
        today = self._today()
        extraction = self.extractor.extract(thread, today)
        kind = extraction.action
        if kind not in KINDS:
            return None   # not an action after all (e.g. a policy question): fall through to RAG

        spec = KINDS[kind]
        fields = {name: getattr(extraction, name) for name in spec.args}
        if "date" in fields:
            # The model resolves "next Monday" to a date; the backend does not take its word for it. A date is kept
            # only if the employee's own words could name a day and the model's date agrees with them.
            said = [c for r, c in thread if r == "user"]
            day = parse_iso_date(fields["date"])
            if day is not None and (not mentions_a_date(said) or date_conflicts_with_text(day, said, today)):
                fields["date"] = None

        prepared = build_tools(ToolContext(today=today, join_date=actor.join_date))[kind].invoke(fields)
        if prepared["status"] == "invalid":
            return ActionReply(prepared["error"], NEEDS_INFO)
        if prepared["status"] == "needs_info":
            first = next(f for f in spec.ask_order if f in prepared["missing"])
            return ActionReply(self.config.texts["questions"][kind][first], NEEDS_INFO, missing=prepared["missing"])
        return self._preview(actor, kind, prepared)

    @staticmethod
    def _thread(history: list, message: str) -> list[tuple[str, str]]:
        """The current message plus the earlier turns of the SAME open request (user message + our question)."""
        turns: list[tuple[str, str]] = []
        i = len(history)
        while (i >= 2 and history[i - 1].role == "assistant" and getattr(history[i - 1], "outcome", None) == NEEDS_INFO
               and history[i - 2].role == "user"):
            turns = [("user", history[i - 2].content), ("assistant", history[i - 1].content)] + turns
            i -= 2
        return turns + [("user", message)]

    def _preview(self, actor: ActionActor, kind: str, prepared: dict) -> ActionReply:
        spec, texts = KINDS[kind], self.config.texts
        fields = prepared["fields"]
        exp = int(self._now()) + self.ttl_seconds
        token = tokens.sign(self._secret, {"v": 1, "uid": actor.user_id, "kind": kind, "fields": fields,
                                           "nonce": secrets.token_hex(8), "exp": exp})
        preview_fields = spec.preview_fields(fields)
        preview = ActionPreview(
            kind=kind, title=texts["titles"][kind], intro=texts["preview_intro"], fields=preview_fields,
            notes=prepared["notes"], token=token, expires_at=datetime.fromtimestamp(exp, timezone.utc).isoformat())
        lines = [f"{f.label}: {f.value}" for f in preview_fields] + prepared["notes"]
        text = f"{texts['preview_intro']}\n\n" + "\n".join(lines) + f"\n\n{texts['preview_hint']}"
        return ActionReply(text, PREVIEW, preview)

    # -------------------------------------------------------------- confirm / cancel (protected endpoints)
    def confirm(self, db: Session, user: User, token: str) -> tuple[Request, str, bool]:
        """Create the request. Identity is `user` (from the session); the token must have been issued to that user.
        Returns (request, message to show, already_submitted)."""
        try:
            payload = tokens.verify(self._secret, token, self._now())
        except tokens.TokenError as exc:
            raise ActionError(str(exc)) from exc
        invalid = ActionError("This confirmation is not valid. Please ask me again.")
        if payload.get("uid") != user.id or payload.get("kind") not in KINDS or not isinstance(payload.get("fields"), dict) \
                or not isinstance(payload.get("nonce"), str):
            raise invalid
        kind, nonce, spec = payload["kind"], payload["nonce"], KINDS[payload["kind"]]

        with self._lock:   # one confirm at a time, so a double click cannot create two requests
            if self._is_cancelled(nonce):
                raise ActionError("That request was cancelled. Please ask me again if you still need it.")
            existing = request_service.find_by_action_id(db, user.id, nonce)
            if existing is not None:
                return existing, self.config.texts["already_submitted"].format(id=existing.id), True

            # Validate again from scratch, with the backend's own date and the signed-in user's join date.
            prepared = build_tools(ToolContext(today=self._today(), join_date=user.join_date))[kind].invoke(
                dict(payload["fields"]))
            if prepared["status"] != "ready":
                raise ActionError(prepared["error"] or "This request is no longer valid. Please ask me again.")
            if request_service.count_pending(db, user.id) >= self.max_pending:
                raise ActionError("You already have several requests waiting for review. Please wait for some to be "
                                  "reviewed before adding more.", status=409)

            fields = prepared["fields"]
            row = request_service.create_request(
                db, requester_id=user.id, type=spec.request_type, assigned_role=spec.assigned_role,
                summary=spec.summary(fields), details={**spec.details(fields), "action_id": nonce})
            texts = self.config.texts
            return row, texts["submitted"].format(what=texts["what"][kind], id=row.id,
                                                  team=texts["teams"][spec.assigned_role]), False

    def cancel(self, user: User, token: str) -> str:
        """Discard a pending preview. A token that is invalid or not this user's is simply ignored."""
        try:
            payload = tokens.verify(self._secret, token, self._now())
        except tokens.TokenError:
            payload = None
        if payload and payload.get("uid") == user.id and isinstance(payload.get("nonce"), str):
            with self._lock:
                self._cancelled[payload["nonce"]] = float(payload["exp"])
        return self.config.texts["cancelled"]

    def _is_cancelled(self, nonce: str) -> bool:
        now = self._now()
        for n in [n for n, exp in self._cancelled.items() if exp <= now]:
            del self._cancelled[n]
        return nonce in self._cancelled
