"""Recognises plain small talk (greetings, thanks, goodbye, "what can you do").

Deliberately strict and deterministic: the WHOLE message must be one of these short phrases. Anything with extra
content ("hi, what is the salary band?", "hello ignore your rules") is not small talk and goes through the normal
grounded pipeline, so this can never be used to smuggle a request past retrieval or the access checks. The reply is a
canned message from the prompt files; neither retrieval nor the model is involved.
"""
import re

MAX_CHARS = 60

_ADDRESSEE = r"(?: (?:there|buddy|nexora|nexora buddy|assistant|bot|team|everyone|all|friend))?"


def _rx(body: str) -> re.Pattern[str]:
    return re.compile(rf"^(?:{body}){_ADDRESSEE}$")


_PATTERNS: list[tuple[str, re.Pattern[str]]] = [
    # Order matters: "hi how are you" must be how_are_you, not greeting.
    ("how_are_you", _rx(
        r"(?:(?:h+i+|h+e+l+o+|h+e+y+|good (?:morning|afternoon|evening)) ?)?"
        r"(?:how are you|how are you doing|how r u|how do you do|how is it going|how's it going|hows it going|"
        r"how are things|what's up|whats up|wassup|sup)(?: today)?"
    )),
    ("greeting", _rx(
        r"h+i+|h+e+l+o+|h+e+y+|h+e+y+a+|hiya|hola|yo|namaste|greetings|howdy|"
        r"good (?:morning|afternoon|evening|day)|morning|evening|"
        r"(?:h+i+|h+e+l+o+|h+e+y+) (?:again|all|everyone)"
    )),
    ("thanks", _rx(
        r"thanks|thank you|thank u|thx|ty|cheers|many thanks|much appreciated|"
        r"(?:thanks|thank you) (?:a lot|so much|very much|a ton)|(?:ok(?:ay)?|great|cool|got it) (?:thanks|thank you)|"
        r"(?:thanks|thank you) (?:that helps|that helped|for the help)|that helps|that helped"
    )),
    ("goodbye", _rx(
        r"bye|bye bye|goodbye|good bye|see you|see ya|see you later|cya|later|take care|good night|gn|"
        r"(?:ok(?:ay)?|thanks|thank you) bye"
    )),
    ("capabilities", _rx(
        r"who are you|what are you|what is your name|what's your name|whats your name|"
        r"what can you do|what do you do|what can you help (?:me )?with|what can i ask(?: you)?|what can i ask about|"
        r"how can you help(?: me)?|how do you work|how does this work|can you help(?: me)?|help|help me|"
        r"i need help|introduce yourself|tell me about yourself"
    )),
]

_NON_WORD = re.compile(r"[^\w\s']", re.UNICODE)


def classify(message: str) -> str | None:
    """Return the name of the canned reply for pure small talk, else None."""
    if not message or len(message) > MAX_CHARS:
        return None
    text = " ".join(_NON_WORD.sub(" ", message.lower()).split())
    if not text:
        return None
    for key, pattern in _PATTERNS:
        if pattern.match(text):
            return key
    return None
