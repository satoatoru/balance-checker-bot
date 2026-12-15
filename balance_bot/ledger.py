"""Balance records and the operations on them.

A record is a plain dict so it can be stored as JSON:

    {"name": str, "username": str | None, "initial": int | None,
     "balance": int | None, "history": [entry, ...]}

`initial` is the total amount handed out, `balance` what is left.
"""

from __future__ import annotations

import re
from typing import Any

Record = dict[str, Any]


class BalanceNotSet(Exception):
    """Raised when an expense is recorded for someone with no balance yet."""


def new_record(
    name: str,
    username: str | None = None,
    initial: int | None = None,
    balance: int | None = None,
) -> Record:
    return {
        "name": name,
        "username": username,
        "initial": initial,
        "balance": balance,
        "history": [],
    }


def normalize(record: Record) -> Record:
    """Fill in keys that are missing in records written by older versions."""
    record.setdefault("name", "Unknown")
    record.setdefault("username", None)
    record.setdefault("initial", None)
    record.setdefault("balance", None)
    record.setdefault("history", [])
    return record


def named_user_id(name: str) -> str:
    """Id for people who were mentioned by name but never wrote to the bot."""
    return "named_" + re.sub(r"\s+", "_", name.lower().strip())


def total_spent(record: Record) -> int:
    return (record["initial"] or 0) - (record["balance"] or 0)


def apply_received(record: Record, amount: int, *, chat_id: str, by_user: str) -> Record:
    """Hand out money: set the balance the first time, add to it afterwards."""
    old_balance, old_initial = record["balance"], record["initial"]
    if old_balance is None:
        record["initial"] = record["balance"] = amount
    else:
        record["initial"] = (old_initial or 0) + amount
        record["balance"] = old_balance + amount

    entry = {
        "action": "received",
        "amount": amount,
        "note": "",
        "chat_id": chat_id,
        "by_user": by_user,
        "old_balance": old_balance,
        "old_initial": old_initial,
        "new_balance": record["balance"],
    }
    record["history"].append(entry)
    return entry


def apply_expense(
    record: Record, amount: int, note: str, *, chat_id: str, by_user: str
) -> Record:
    """Record a spend. `amount` is negative."""
    if record["balance"] is None:
        raise BalanceNotSet(record["name"])

    old_balance = record["balance"]
    record["balance"] = old_balance + amount
    entry = {
        "action": "expense",
        "amount": amount,
        "note": note,
        "chat_id": chat_id,
        "by_user": by_user,
        "old_balance": old_balance,
        "new_balance": record["balance"],
    }
    record["history"].append(entry)
    return entry


def undo_last(record: Record) -> Record | None:
    """Revert the most recent operation and return it, or None if there is none."""
    if not record["history"]:
        return None

    entry = record["history"].pop()
    if entry["action"] == "received":
        old_balance = entry.get("old_balance")
        if "old_initial" in entry:
            record["initial"] = entry["old_initial"]
        elif old_balance is None:
            record["initial"] = None
        else:
            # Entry written before old_initial was tracked.
            record["initial"] = (record["initial"] or 0) - entry["amount"]
        record["balance"] = old_balance
    else:
        record["balance"] -= entry["amount"]
    return entry


def find_by_username(data: dict, username: str) -> tuple[str, Record] | None:
    username = username.lstrip("@").lower()
    for user_id, record in data.items():
        if (record.get("username") or "").lower() == username:
            return user_id, record
    return None


def find_by_name(data: dict, name: str) -> tuple[str, Record] | None:
    """Fuzzy lookup: exact match, then substring overlap, then first name."""
    query = name.lower().strip()
    best: tuple[str, Record] | None = None
    best_score = 0.5  # anything weaker is treated as "not found"

    for user_id, record in data.items():
        candidate = (record.get("name") or "").lower()
        if not candidate:
            continue
        if query == candidate:
            return user_id, record

        if query == candidate.split()[0]:
            score = 0.8
        elif query in candidate:
            score = len(query) / len(candidate)
        elif candidate in query:
            score = len(candidate) / len(query)
        else:
            continue

        if score > best_score:
            best, best_score = (user_id, record), score
    return best
