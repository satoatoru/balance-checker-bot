"""Telegram handlers. Balance logic lives in ledger.py, parsing in parsing.py."""

from __future__ import annotations

import logging
import re

from telegram import Update, User
from telegram.ext import ContextTypes

from . import ledger, parsing
from .ledger import BalanceNotSet, Record
from .parsing import format_amount
from .storage import JsonStore

log = logging.getLogger(__name__)

HELP_TEXT = (
    "Установить или пополнить баланс:\n"
    "  получил 12500\n"
    "  Баланс Анна получил 15000\n"
    "  @username получил 20000\n"
    "  для Ивана выдано 20000\n\n"
    "Записать трату:\n"
    "  -2000 такси\n"
    "  Баланс Анна -1500 обед\n"
    "  @username -1000 такси\n"
    "  для Ивана потратил 3000\n\n"
    "Узнать баланс:\n"
    "  баланс\n"
    "  Баланс Анна\n"
    "  @username\n"
    "  сколько у Ивана\n\n"
    "Команды:\n"
    "  /history [@username | имя] - последние операции\n"
    "  /balance - балансы всех участников\n"
    "  /users - все пользователи\n"
    "  /cancel [@username | имя] - отменить последнюю операцию"
)

# In group chats the bot only reacts to messages that look like a command.
_COMMAND_HINT = re.compile(
    r"^[+-]\s*\d"
    r"|\b(?:получил|получила|выдал|выдала|выдано|потратил|потратила|трата"
    r"|списал|списала|баланс|остаток|сколько)\b"
    r"|@\w+"
    r"|\bдля\s+\w+",
    re.IGNORECASE,
)

HISTORY_LIMIT = 15


def _store(context: ContextTypes.DEFAULT_TYPE) -> JsonStore:
    return context.application.bot_data["store"]


def _get_actor(data: dict, user: User) -> Record:
    record = data.setdefault(str(user.id), ledger.new_record(user.full_name))
    ledger.normalize(record)
    record["name"] = user.full_name
    if user.username:
        record["username"] = user.username
    return record


def _resolve_target(data: dict, actor_id: str, target_name: str) -> tuple[str, Record]:
    """Find the record an operation is meant for, creating one for new names."""
    actor = data[actor_id]
    wanted = target_name.lower()
    if wanted in (actor["name"].lower(), (actor.get("username") or "").lower()):
        return actor_id, actor

    found = ledger.find_by_username(data, target_name) or ledger.find_by_name(
        data, target_name
    )
    if found:
        return found[0], ledger.normalize(found[1])

    new_id = ledger.named_user_id(target_name)
    record = data.setdefault(
        new_id, ledger.new_record(target_name, initial=0, balance=0)
    )
    return new_id, ledger.normalize(record)


def _lookup(data: dict, actor_id: str, query: str) -> tuple[str, Record] | None:
    """Resolve the argument of /history and /cancel; empty means the caller."""
    query = query.strip()
    if not query:
        record = data.get(actor_id)
        return (actor_id, ledger.normalize(record)) if record else None

    found = None
    if query.startswith("@"):
        found = ledger.find_by_username(data, query)
    found = found or ledger.find_by_name(data, query.lstrip("@"))
    return (found[0], ledger.normalize(found[1])) if found else None


async def handle_message(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    message = update.effective_message
    if message is None or not message.text:
        return

    chat, user = update.effective_chat, update.effective_user
    text = message.text.strip()

    bot_username = context.bot.username or ""
    bot_mention = (
        re.compile(rf"@{re.escape(bot_username)}\b", re.IGNORECASE)
        if bot_username
        else None
    )
    mentioned = bool(bot_mention and bot_mention.search(text))
    if bot_mention:
        text = bot_mention.sub("", text).strip()

    if chat.type in ("group", "supergroup") and not (
        mentioned or _COMMAND_HINT.search(text)
    ):
        return

    store = _store(context)
    data = store.load()
    actor_id = str(user.id)
    actor = _get_actor(data, user)

    target_name = actor["name"]
    mentions = parsing.extract_mentions(text)
    if mentions:
        target_name = mentions[0]
        text = re.sub(rf"@{re.escape(mentions[0])}", "", text, count=1).strip()
    text, target_name = parsing.extract_target(text, target_name)

    target_id, target = _resolve_target(data, actor_id, target_name)
    log.debug("chat=%s actor=%s target=%s text=%r", chat.id, actor_id, target_id, text)

    chat_id, by_user = str(chat.id), user.full_name
    via = f"\nОперацию выполнил: {by_user}" if target_id != actor_id else ""

    received = parsing.match_received(text)
    if received is not None:
        first_time = target["balance"] is None
        entry = ledger.apply_received(target, received, chat_id=chat_id, by_user=by_user)
        store.save(data)

        verb = "Выдано" if first_time else "Добавлено"
        lines = [f"{verb} для {target['name']}: {format_amount(received)}"]
        if entry["old_balance"] is not None:
            lines.append(f"Было: {format_amount(entry['old_balance'])}")
        lines.append(f"Стало: {format_amount(target['balance'])}")
        await message.reply_text("\n".join(lines) + via)
        return

    expense = parsing.match_expense(text)
    if expense:
        amount, note = expense
        try:
            entry = ledger.apply_expense(
                target, amount, note, chat_id=chat_id, by_user=by_user
            )
        except BalanceNotSet:
            await message.reply_text(
                f"У {target['name']} ещё не установлен баланс.\n"
                f"Напишите: Баланс {target['name']} получил 10000"
            )
            return
        store.save(data)

        spent = format_amount(abs(amount)) + (f" - {note}" if note else "")
        await message.reply_text(
            f"Пользователь: {target['name']}\n"
            f"Было: {format_amount(entry['old_balance'])}\n"
            f"Списано: {spent}\n"
            f"Стало: {format_amount(target['balance'])}" + via
        )
        if target["balance"] < 0:
            await message.reply_text(
                f"Внимание: остаток {target['name']} ушёл в минус "
                f"({format_amount(target['balance'])})."
            )
        return

    if parsing.is_balance_query(text):
        if target["balance"] is None:
            await message.reply_text(
                f"У {target['name']} ещё не установлен баланс.\n"
                f"Напишите: Баланс {target['name']} получил 10000"
            )
            return
        await message.reply_text(
            f"Баланс {target['name']}: {format_amount(target['balance'])}\n"
            f"Выдано всего: {format_amount(target['initial'] or 0)}\n"
            f"Потрачено: {format_amount(ledger.total_spent(target))}"
        )
        return

    await message.reply_text("Не понял команду.\n\n" + HELP_TEXT)


async def cmd_help(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    await update.message.reply_text(HELP_TEXT)


async def cmd_history(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    data = _store(context).load()
    actor_id = str(update.effective_user.id)
    query = " ".join(context.args or [])

    found = _lookup(data, actor_id, query)
    if found is None:
        await update.message.reply_text(
            f"Пользователь '{query}' не найден." if query else "История пуста."
        )
        return

    target_id, record = found
    own = target_id == actor_id
    if not record["history"]:
        await update.message.reply_text(
            "Ваша история пуста." if own else f"История {record['name']} пуста."
        )
        return

    shown = record["history"][-HISTORY_LIMIT:]
    first_index = len(record["history"]) - len(shown) + 1
    lines = ["Ваши операции:" if own else f"Операции {record['name']}:"]

    for index, entry in enumerate(shown, start=first_index):
        via = ""
        if entry.get("by_user") and entry["by_user"] != record["name"]:
            via = f" (через {entry['by_user']})"
        if entry["action"] == "received":
            was = ""
            if entry.get("old_balance") is not None:
                was = f" (было {format_amount(entry['old_balance'])})"
            lines.append(f"{index}. получено {format_amount(entry['amount'])}{was}{via}")
        else:
            note = f" - {entry['note']}" if entry.get("note") else ""
            lines.append(f"{index}. {format_amount(entry['amount'])}{note}{via}")

    lines.append("")
    lines.append(f"Баланс: {format_amount(record['balance'])}")
    if record["initial"] is not None:
        lines.append(f"Выдано всего: {format_amount(record['initial'])}")
        lines.append(f"Потрачено: {format_amount(ledger.total_spent(record))}")
    lines.append(f"Всего операций: {len(record['history'])}")
    await update.message.reply_text("\n".join(lines))


async def cmd_balance(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    data = _store(context).load()
    records = [r for r in data.values() if r.get("balance") is not None]
    if not records:
        await update.message.reply_text("Ни у кого нет установленного баланса.")
        return

    lines = ["Балансы участников:"]
    lines += [f"- {r.get('name', 'Unknown')}: {format_amount(r['balance'])}" for r in records]
    lines.append(f"Итого: {format_amount(sum(r['balance'] for r in records))}")
    await update.message.reply_text("\n".join(lines))


async def cmd_users(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    data = _store(context).load()
    with_balance, without_balance = [], []
    for user_id, record in data.items():
        if not record.get("name"):
            continue
        line = f"- {record['name']}: {format_amount(record.get('balance'))} (id {user_id[:10]})"
        (with_balance if record.get("balance") is not None else without_balance).append(line)

    if not with_balance and not without_balance:
        await update.message.reply_text("Пользователей пока нет.")
        return

    lines = ["Пользователи:"]
    if with_balance:
        lines += ["", "С балансом:"] + with_balance
    if without_balance:
        lines += ["", "Без баланса:"] + without_balance
    await update.message.reply_text("\n".join(lines))


async def cmd_cancel(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    store = _store(context)
    data = store.load()
    actor_id = str(update.effective_user.id)
    query = " ".join(context.args or [])

    found = _lookup(data, actor_id, query)
    entry = ledger.undo_last(found[1]) if found else None
    if entry is None:
        await update.message.reply_text("Нет операций для отмены.")
        return
    store.save(data)

    record = found[1]
    if entry["action"] == "received":
        text = f"Отменено пополнение: {format_amount(entry['amount'])}"
    else:
        text = f"Отменена трата: {format_amount(entry['amount'])}"
        if entry.get("note"):
            text += f" ({entry['note']})"
    await update.message.reply_text(
        f"{text}\nТекущий баланс {record['name']}: {format_amount(record['balance'])}"
    )
