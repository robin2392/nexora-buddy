"""Loads versioned prompt files from config/prompts. Prompt text never lives in application code."""
import secrets
from dataclasses import dataclass, field
from pathlib import Path

import yaml

CANARY_PLACEHOLDER = "{{CANARY}}"


class PromptError(RuntimeError):
    pass


@dataclass(frozen=True)
class PromptBundle:
    version: str
    system: str           # contains the per-process canary
    canary: str           # if this ever appears in model output, the system prompt leaked
    messages: dict[str, str]   # canned user-facing messages (fallbacks, errors)
    routing: dict[str, list[str]] = field(default_factory=dict)  # team -> keywords; optional per version


def load_prompts(prompts_dir: str | Path, version: str, canary: str | None = None) -> PromptBundle:
    base = Path(prompts_dir)
    system_file = base / f"system.{version}.md"
    messages_file = base / f"messages.{version}.yaml"
    for f in (system_file, messages_file):
        if not f.is_file():
            raise PromptError(f"Prompt file missing for version '{version}': {f.name}")
    system = system_file.read_text(encoding="utf-8").strip()
    if not system:
        raise PromptError(f"{system_file.name} is empty.")
    canary = canary or f"NXC-{secrets.token_hex(8)}"
    if CANARY_PLACEHOLDER in system:
        system = system.replace(CANARY_PLACEHOLDER, canary)
    try:
        messages = yaml.safe_load(messages_file.read_text(encoding="utf-8")) or {}
    except yaml.YAMLError as exc:
        raise PromptError(f"{messages_file.name} is not valid YAML.") from exc
    required = {"no_evidence", "unanswerable", "off_topic", "blocked", "unavailable", "timeout",
                "greeting", "how_are_you", "thanks", "goodbye", "capabilities"}
    missing = required - set(messages)
    if missing:
        raise PromptError(f"{messages_file.name} is missing messages: {sorted(missing)}")
    messages = {k: str(v).strip() for k, v in messages.items()}
    routing = _load_routing(base / f"routing.{version}.yaml", messages)
    return PromptBundle(version=version, system=system, canary=canary, messages=messages, routing=routing)


def _load_routing(path: Path, messages: dict[str, str]) -> dict[str, list[str]]:
    """Optional. Each team that has keywords needs its two canned replies, otherwise loading fails loudly."""
    if not path.is_file():
        return {}
    try:
        data = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
    except yaml.YAMLError as exc:
        raise PromptError(f"{path.name} is not valid YAML.") from exc
    if not isinstance(data, dict):
        raise PromptError(f"{path.name} must map team names to keyword lists.")
    routing: dict[str, list[str]] = {}
    for team, words in data.items():
        if team not in ("it", "hr"):
            raise PromptError(f"{path.name}: unknown team '{team}' (use 'it' or 'hr').")
        if not isinstance(words, list) or not all(isinstance(w, str) and w.strip() for w in words):
            raise PromptError(f"{path.name}: '{team}' must be a list of non-empty strings.")
        missing = {f"no_evidence_{team}", f"unanswerable_{team}"} - set(messages)
        if words and missing:
            raise PromptError(f"messages for version are missing {sorted(missing)} needed by {path.name}.")
        routing[team] = [w.strip() for w in words]
    return routing
