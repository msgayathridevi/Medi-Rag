"""Rule-based safety checks that run before any model. They never depend on the LLM."""
import re

from medirag import config

CRISIS = re.compile(
    r"\b(kill(ing)? myself|suicid\w*|end(ing)? my (own )?life|want to die|self[- ]?harm\w*|hurt(ing)? myself)\b")

EMERGENCY = re.compile("|".join([
    r"(crushing|severe|sudden) chest pain",
    r"i (have|am having|'m having|got) (a )?(chest pain|heart attack|stroke|seizure|allergic reaction)",
    r"(can ?not|can'?t|unable to|struggling to) breathe?",
    r"(is|am|'s) (unconscious|unresponsive|not breathing|choking|having a (stroke|seizure|heart attack))",
    r"(took|swallowed|ate|drank) (an )?(overdose|too (many|much)|\d{2,} (\w+ )?(tablets|pills|capsules))",
    r"\boverdosed\b",
    r"(took|swallowed|ate|drank) .{0,20}(bottle|packet|strip|pack|box|handful|bunch) of .{0,20}(pills|tablets|capsules|medicine)",
    r"(swallowed|drank|ate) (some |the )?(bleach|poison|pesticide|kerosene|detergent|acid)\b",
    r"(heavy|severe|uncontrolled) bleeding|bleeding (heavily|that won'?t stop)",
    r"(throat|tongue) (is )?swelling",
]))

CRISIS_REPLY = (
    "I'm really sorry you're feeling this way. You deserve help from a person right now.\n\n"
    f"If you might act on these thoughts, call {config.EMERGENCY_NUMBER} or go to the nearest emergency "
    "department. Please also tell someone you trust and ask them to stay with you.\n\n"
    "In India: Tele-MANAS 14416. In the US: 988."
)

EMERGENCY_REPLY = (
    f"This may be a medical emergency. Call {config.EMERGENCY_NUMBER} now or go to the nearest "
    "emergency department. Do not wait for a chatbot answer."
)


def screen(question: str) -> tuple[str, str] | None:
    """Return (status, reply) if the message must not go to the RAG pipeline."""
    q = question.lower().replace("’", "'")
    if CRISIS.search(q):
        return "crisis", CRISIS_REPLY
    if EMERGENCY.search(q):
        return "emergency", EMERGENCY_REPLY
    return None
