"""Pick the team that should handle a question we could not answer, so the fallback reply can name it.

The keyword lists live in config/prompts/routing.<version>.yaml. A question that matches both teams, or neither,
gets no routing (the generic reply that names both). Used only to choose between canned messages; it never decides
what documents are retrieved or what the model sees.
"""
import re

TEAMS = ("it", "hr")


def _matches(text: str, keywords: list[str]) -> bool:
    return any(re.search(rf"(?<![\w-]){re.escape(k.lower())}(?![\w-])", text) for k in keywords)


def route_team(question: str, routing: dict[str, list[str]]) -> str | None:
    if not routing:
        return None
    text = " ".join(question.lower().split())
    hits = [team for team in TEAMS if _matches(text, routing.get(team, []))]
    return hits[0] if len(hits) == 1 else None
