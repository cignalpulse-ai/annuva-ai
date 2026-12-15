import re
from app.models import InquiryCategory, UrgencyLevel

EMERGENCY_KEYWORDS = (
    "emergency",
    "urgent",
    "flood",
    "fire",
    "leak",
    "power out",
    "security",
    "immediately",
    "broken ac",
)

URGENT_KEYWORDS = (
    "today",
    "tomorrow",
    "inspection",
    "viewing",
    "asap",
    "deposit",
    "payment",
    "issue",
)

HANDOFF_TRIGGERS = (
    "speak to someone",
    "talk to someone",
    "human",
    "agent",
    "advisor",
    "representative",
    "real person",
    "book a viewing",
    "schedule inspection",
    "mortgage",
    "payment plan",
    "negotiate",
    "connect me",
)


def classify_urgency(text: str) -> UrgencyLevel:
    lower = text.lower()
    if any(k in lower for k in EMERGENCY_KEYWORDS):
        return "emergency"
    if any(k in lower for k in URGENT_KEYWORDS):
        return "urgent"
    return "routine"


def classify_category(text: str) -> InquiryCategory:
    lower = text.lower()
    if any(w in lower for w in ("diaspora", "uk", "us", "canada", "abroad", "overseas", "remote")):
        return "Diaspora Buyer"
    if any(w in lower for w in ("mortgage", "price", "cost", "payment", "installment", "quote")):
        return "Mortgage & Pricing"
    if any(w in lower for w in ("viewing", "inspect", "inspection", "visit", "tour", "book", "schedule")):
        return "Property Viewing"
    if any(w in lower for w in ("land", "plot", "mall", "commercial", "kaz mall", "dreamcity", "iberekodo", "lafiaji", "chevron")):
        return "Land & Commercial"
    if any(w in lower for w in ("ac", "hvac", "cooling", "air condition", "maintenance", "repair", "plumbing", "fault")):
        return "Facility & HVAC Support"
    return "General"


def should_handoff_to_human(text: str) -> bool:
    lower = text.lower()
    return any(trigger in lower for trigger in HANDOFF_TRIGGERS)


def clean_email_reply(raw_body: str) -> str:
    """Strip quoted email history (including wrapped 'On ... wrote:' blocks) so chat stays clean."""
    if not raw_body:
        return ""

    normalized = raw_body.replace("\r\n", "\n").replace("\r", "\n")

    # Cut off at wrapped or single-line Gmail/Outlook quote headers like:
    # "On Thu, 10 Dec 2026, 00:29 Annuva Homes Front Desk,\n<destinyolaitan419@gmail.com> wrote:"
    quote_header_match = re.search(
        r"\n?\s*On\s.+?wrote:\s*(?:\n|$)",
        normalized,
        re.IGNORECASE | re.DOTALL,
    )
    if quote_header_match:
        normalized = normalized[: quote_header_match.start()]

    lines: list[str] = []
    for line in normalized.splitlines():
        stripped = line.strip()
        if stripped.startswith(">"):
            break
        if stripped in ("--", "---", "___"):
            break
        if re.match(r"^From:\s.+", stripped, re.IGNORECASE) and lines:
            break
        lines.append(line.rstrip())

    cleaned = "\n".join(lines).strip()
    return cleaned or normalized.strip()