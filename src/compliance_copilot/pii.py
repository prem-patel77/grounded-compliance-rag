"""Regex PII scrubber for queries and logs. Swap in Presidio later for names/addresses."""
import re

_PATTERNS = [
    ("EMAIL", re.compile(r"\b[\w.+-]+@[\w-]+\.[\w.-]+\b")),
    ("PHONE", re.compile(r"\b(?:\+?1[ -.]?)?\(?\d{3}\)?[ -.]?\d{3}[ -.]?\d{4}\b")),
    ("CARD", re.compile(r"\b(?:\d[ -]?){13,16}\b")),
    ("SIN", re.compile(r"\b\d{3}[ -]?\d{3}[ -]?\d{3}\b")),
    ("ACCOUNT", re.compile(r"\b(?:acct|account)[ #:]*\d{5,12}\b", re.I)),
]


def _luhn(digits: str) -> bool:
    total = 0
    for i, ch in enumerate(reversed(digits)):
        d = int(ch)
        if i % 2:
            d = d * 2 - 9 if d > 4 else d * 2
        total += d
    return total % 10 == 0


def scrub(text: str) -> tuple[str, list[str]]:
    """Return (redacted_text, list_of_entity_types_found)."""
    found: list[str] = []
    for label, pat in _PATTERNS:
        def repl(m, label=label):
            digits = re.sub(r"\D", "", m.group())
            if label in ("SIN", "CARD") and not _luhn(digits):
                return m.group()  # not a valid number, leave it
            found.append(label)
            return f"[{label}]"
        text = pat.sub(repl, text)
    return text, found
