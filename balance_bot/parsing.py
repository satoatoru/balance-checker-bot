"""Parsing of free-form chat messages.

The bot is used in Russian-speaking chats, so the trigger words are Russian.
Everything here is pure functions with no Telegram dependency, which keeps
it easy to test.
"""

from __future__ import annotations

import re

_NUMBER = r"[0-9\s ]+"
_RECEIVE_WORDS = "получил|получила|выдано|выдал|выдала"
_SPEND_WORDS = "потратил|потратила|трата|списал|списала"

_RECEIVED_RE = re.compile(
    rf"(?:{_RECEIVE_WORDS})\s*[:\-–]?\s*([0-9\s +-]+)", re.IGNORECASE
)
_EXPENSE_MINUS_RE = re.compile(rf"^-\s*({_NUMBER})(?:\s+(.*))?$", re.DOTALL)
_EXPENSE_WORD_RE = re.compile(
    rf"(?:{_SPEND_WORDS})\s*[:\-–]?\s*({_NUMBER})(?:\s+(.*))?$",
    re.IGNORECASE | re.DOTALL,
)

# Words that start an operation. A name in front of them is the target person.
_OPERATION = rf"(?:[+-]\s*\d|(?:{_RECEIVE_WORDS}|{_SPEND_WORDS})\b)"
_NAME = r"([а-яёa-z][а-яёa-z ]*?)"

_TARGET_PATTERNS = [
    # "Anna: ..." or "Баланс Anna: ..."
    re.compile(rf"^(?:баланс\s+)?{_NAME}\s*:\s*", re.IGNORECASE),
    # "Баланс Anna", "для Anna получил 100", "Баланс Anna -50 обед"
    re.compile(
        rf"^(?:баланс|для)\s+{_NAME}(?=\s+{_OPERATION}|\s*$)", re.IGNORECASE
    ),
    # "сколько у Anna", "остаток у Anna"
    re.compile(rf"^(?:сколько|остаток)\s+у\s+{_NAME}\s*$", re.IGNORECASE),
    # "Anna потратил 500", "Anna -500 такси"
    re.compile(rf"^{_NAME}(?=\s+{_OPERATION})", re.IGNORECASE),
]

_BALANCE_QUERY_RE = re.compile(r"(баланс|остаток|сколько|balance)", re.IGNORECASE)


def parse_int_amount(raw: str | None) -> int | None:
    """Turn '12 500', '12,500' or '+300' into an int; None if it isn't a number."""
    if raw is None:
        return None
    cleaned = raw.replace(" ", "").replace(" ", "").replace(",", "")
    if not re.fullmatch(r"[+-]?\d+", cleaned):
        return None
    return int(cleaned)


def format_amount(value: int | None) -> str:
    """Format with spaces as thousands separator: 12500 -> '12 500'."""
    if value is None:
        return "не установлен"
    return f"{value:,}".replace(",", " ")


def match_received(text: str) -> int | None:
    """Return the amount for messages like 'получил 15000', else None."""
    match = _RECEIVED_RE.search(text)
    return parse_int_amount(match.group(1)) if match else None


def match_expense(text: str) -> tuple[int, str] | None:
    """Return (negative_amount, note) for '-1000 lunch' or 'потратил 1000 lunch'."""
    text = text.strip()
    match = _EXPENSE_MINUS_RE.match(text) or _EXPENSE_WORD_RE.search(text)
    if not match:
        return None
    amount = parse_int_amount(match.group(1))
    if amount is None:
        return None
    return -abs(amount), (match.group(2) or "").strip()


def extract_target(text: str, default_name: str) -> tuple[str, str]:
    """Split '<name> <operation>' into (remaining_text, name).

    Falls back to default_name when the message does not name anyone.
    """
    text = text.strip()
    for pattern in _TARGET_PATTERNS:
        match = pattern.match(text)
        if match:
            return text[match.end():].strip(), match.group(1).strip()
    return text, default_name


def is_balance_query(text: str) -> bool:
    """True for 'баланс', 'сколько', or an empty message after the name was removed."""
    return text == "" or bool(_BALANCE_QUERY_RE.search(text))


def extract_mentions(text: str) -> list[str]:
    return re.findall(r"@(\w+)", text)
