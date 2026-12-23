"""The prepare_* tools. They only VALIDATE and BUILD A PREVIEW: no database session, no user id, no role is
passed in by the model, nothing is written, nothing is submitted.

The deterministic rules live in plain functions (testable without LangChain). `build_tools` wraps them as LangChain
tools, binding the backend's own facts (today's date, the signed-in user's join date) so the model cannot supply them.
LangChain is imported inside `build_tools`, so importing the app does not pay for it.
"""
import re
from dataclasses import dataclass
from datetime import date, timedelta
from typing import Optional

from pydantic import BaseModel, ConfigDict

WFH_MAX_DAYS_AHEAD = 60
ITEM_MIN, ITEM_MAX = 2, 80     # an asset type or a software name
NEW_JOINER_OFFICE_DAYS = 30   # Work From Home Policy: new joiners work from the office for their first 30 days
REASON_MIN, REASON_MAX = 3, 300

_CONTROL = re.compile(r"[\x00-\x1f\x7f]")
_WEEKDAYS = ["monday", "tuesday", "wednesday", "thursday", "friday", "saturday", "sunday"]


@dataclass(frozen=True)
class ToolContext:
    """Facts the BACKEND knows. Never taken from the model or the browser."""

    today: date
    join_date: date | None


def clean_text(value: object, limit: int) -> str | None:
    """Collapse whitespace, drop control characters, cap the length. None when nothing is left."""
    if not isinstance(value, str):
        return None
    text = " ".join(_CONTROL.sub(" ", value).split())
    return text[:limit] if text else None


def pretty_date(d: date) -> str:
    return f"{d:%A}, {d.day} {d:%B %Y}"


def _result(status: str, *, missing=(), error=None, fields=None, notes=()) -> dict:
    return {"status": status, "missing": list(missing), "error": error, "fields": fields, "notes": list(notes)}


def parse_iso_date(value: object) -> date | None:
    if not isinstance(value, str):
        return None
    try:
        return date.fromisoformat(value.strip())
    except ValueError:
        return None


_DATE_WORDS = re.compile(
    r"\b(today|tonight|tomorrow|day\s+after|next|this|coming|week|weekend|month|"
    r"mon|tue|tues|wed|thu|thur|thurs|fri|sat|sun|monday|tuesday|wednesday|thursday|friday|saturday|sunday|"
    r"jan|feb|mar|apr|may|jun|jul|aug|sep|sept|oct|nov|dec|january|february|march|april|june|july|august|september|"
    r"october|november|december)\b|\d{4}-\d{1,2}-\d{1,2}|\b\d{1,2}\s*[/.-]\s*\d{1,2}\b|\b\d{1,2}(?:st|nd|rd|th)\b",
    re.IGNORECASE)


def mentions_a_date(texts: list[str]) -> bool:
    """False when nothing the employee wrote could name a day. A date the model produced anyway is made up."""
    return any(_DATE_WORDS.search(t) for t in texts)


def date_conflicts_with_text(d: date, texts: list[str], today: date) -> bool:
    """Cheap cross-check of the model's date against what the employee wrote: if they named a weekday, or said
    "tomorrow", the date must agree. The model resolves "next Monday"; the backend does not take its word for it."""
    text = " ".join(texts).lower()
    named = {i for i, name in enumerate(_WEEKDAYS) if re.search(rf"\b{name}s?\b", text)}
    if named and d.weekday() not in named:
        return True
    if re.search(r"\bday after tomorrow\b", text):
        return d != today + timedelta(days=2) and not named
    if re.search(r"\btomorrow\b", text):
        return d != today + timedelta(days=1) and not named
    return False


def prepare_wfh(date_value: object, reason_value: object, ctx: ToolContext) -> dict:
    """status: needs_info (ask for `missing`), invalid (`error` explains, fixable by the employee) or ready."""
    if date_value is None or (isinstance(date_value, str) and not date_value.strip()):
        return _result("needs_info", missing=["date"])
    day = parse_iso_date(date_value)
    if day is None:
        return _result("needs_info", missing=["date"])

    if day < ctx.today:
        return _result("invalid", error=f"{pretty_date(day)} has already passed. Please choose today or a later date.")
    if day.weekday() >= 5:
        return _result("invalid", error=f"{pretty_date(day)} is a weekend. Work from home applies to working days "
                                        "(Monday to Friday), so please choose a weekday.")
    if (day - ctx.today).days > WFH_MAX_DAYS_AHEAD:
        return _result("invalid", error=f"That date is too far ahead. You can request work from home up to "
                                        f"{WFH_MAX_DAYS_AHEAD} days in advance.")
    if day.weekday() == 1 and day.day <= 7:
        return _result("invalid", error=f"{pretty_date(day)} is the company all-hands day (the first Tuesday of the "
                                        "month), and working from home is not permitted on all-hands days. "
                                        "Please choose another date.")
    if ctx.join_date is None:
        # Never skip a policy check because the data for it is missing.
        return _result("invalid", error="I can't check your joining date right now, so I can't validate this against "
                                        "the new-joiner rule. Please contact HR (hr@nexora.example) to request it.")
    first_wfh_day = ctx.join_date + timedelta(days=NEW_JOINER_OFFICE_DAYS)
    if day < first_wfh_day:
        return _result("invalid", error=f"New joiners work from the office full time for their first "
                                        f"{NEW_JOINER_OFFICE_DAYS} days. Based on your joining date you can request "
                                        f"work from home from {pretty_date(first_wfh_day)}.")

    reason, problem = _reason_problem(reason_value)
    if problem is not None:
        return problem

    notes = []
    if day.weekday() in (1, 2, 3):
        notes.append("Tuesday to Thursday are office anchor days, so this request may need extra approval.")
    notes.append("HR receives the request for review. Approval is not automatic.")
    return _result("ready", fields={"date": day.isoformat(), "reason": reason}, notes=notes)


def _reason_problem(reason_value: object) -> tuple[str | None, dict | None]:
    """(clean reason, None) when usable, else (None, the result to return)."""
    if reason_value is None or (isinstance(reason_value, str) and not reason_value.strip()):
        return None, _result("needs_info", missing=["reason"])
    reason = clean_text(reason_value, 10_000)
    if reason is None or len(reason) < REASON_MIN:
        return None, _result("needs_info", missing=["reason"])
    if len(reason) > REASON_MAX:
        return None, _result("invalid", error=f"Please keep the reason under {REASON_MAX} characters.")
    return reason, None


def _prepare_item(field: str, label: str, value: object, reason_value: object, notes: list[str]) -> dict:
    """Shared by the asset and software requests: one named item plus a business reason."""
    if value is None or (isinstance(value, str) and not value.strip()):
        return _result("needs_info", missing=[field])
    item = clean_text(value, 10_000)
    if item is None or len(item) < ITEM_MIN:
        return _result("needs_info", missing=[field])
    if len(item) > ITEM_MAX:
        return _result("invalid", error=f"Please give the {label} in a few words (under {ITEM_MAX} characters).")
    reason, problem = _reason_problem(reason_value)
    if problem is not None:
        return problem
    return _result("ready", fields={field: item, "reason": reason}, notes=notes)


def prepare_asset(asset_type: object, reason_value: object, ctx: ToolContext) -> dict:
    return _prepare_item("asset_type", "item", asset_type, reason_value, [
        "Assets above INR 25,000 need manager approval under the Asset Policy.",
        "The IT team receives the request for review. Approval is not automatic."])


def prepare_software(software_name: object, reason_value: object, ctx: ToolContext) -> dict:
    return _prepare_item("software_name", "software name", software_name, reason_value, [
        "Some tools are pre-approved; licences above INR 50,000 a year need manager and department head approval.",
        "The IT team receives the request for review. Approval is not automatic."])


# ---------------------------------------------------------------------------------------------------------------
class WfhArgs(BaseModel):
    """The only arguments the model-facing side of the tool has. No user id, no role, no status."""

    model_config = ConfigDict(extra="forbid")
    date: Optional[str] = None
    reason: Optional[str] = None


class AssetArgs(BaseModel):
    model_config = ConfigDict(extra="forbid")
    asset_type: Optional[str] = None
    reason: Optional[str] = None


class SoftwareArgs(BaseModel):
    model_config = ConfigDict(extra="forbid")
    software_name: Optional[str] = None
    reason: Optional[str] = None


def build_tools(ctx: ToolContext) -> dict:
    """LangChain tools keyed by action kind, bound to the backend's own context."""
    from langchain_core.tools import StructuredTool

    def prepare_wfh_request(date: Optional[str] = None, reason: Optional[str] = None) -> dict:
        return prepare_wfh(date, reason, ctx)

    wfh = StructuredTool.from_function(
        func=prepare_wfh_request, name="prepare_wfh_request", args_schema=WfhArgs,
        description="Validate a work-from-home request (date YYYY-MM-DD and reason) and return what is missing or a "
                    "preview. Does not submit anything.")

    def prepare_asset_request(asset_type: Optional[str] = None, reason: Optional[str] = None) -> dict:
        return prepare_asset(asset_type, reason, ctx)

    def prepare_software_access_request(software_name: Optional[str] = None, reason: Optional[str] = None) -> dict:
        return prepare_software(software_name, reason, ctx)

    asset = StructuredTool.from_function(
        func=prepare_asset_request, name="prepare_asset_request", args_schema=AssetArgs,
        description="Validate a hardware or asset request (asset type and reason) and return what is missing or a "
                    "preview. Does not submit anything.")
    software = StructuredTool.from_function(
        func=prepare_software_access_request, name="prepare_software_access_request", args_schema=SoftwareArgs,
        description="Validate a software access request (software name and reason) and return what is missing or a "
                    "preview. Does not submit anything.")
    return {"wfh_request": wfh, "asset_request": asset, "software_access_request": software}
