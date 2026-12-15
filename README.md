# Balance Checker Bot

A Telegram bot that keeps a running balance for each person in a chat. You write
messages the way you would to a colleague ("-1500 lunch", "Anna received 15000"), and the bot parses
them, updates the balance and keeps a history that can be undone.

Built with Python and [python-telegram-bot](https://python-telegram-bot.org/) (async API).
Data is stored in a single JSON file. The bot's messages and trigger words are in Russian.

## Message formats

| Intent | Examples |
|---|---|
| Hand out / top up | `получил 12500`, `Баланс Анна получил 15000`, `@username получил 20000`, `для Ивана выдано 20000` |
| Record a spend | `-2000 пицца`, `Баланс Анна -1500 обед`, `@username -1000 такси`, `для Ивана потратил 3000` |
| Check a balance | `баланс`, `Баланс Анна`, `@username`, `сколько у Ивана` |

Amounts may contain spaces or commas (`12 500`). The first time someone receives money, that amount becomes their
starting balance; later amounts are added to it. A spend that takes the balance below zero is recorded
and the bot posts a warning.

In group chats the bot only reacts to messages that look like a command or mention it,
so normal conversation is ignored.

## Commands

| Command | What it does |
|---|---|
| `/help` | Show the formats above |
| `/history [@username or name]` | Last 15 operations with totals |
| `/balance` | Balances of everyone who has one |
| `/users` | All known users |
| `/cancel [@username or name]` | Undo the last operation |

## Run locally

Requires Python 3.10+.

```bash
python -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env        # then put your token from @BotFather into .env
python bot.py
```

### Docker

```bash
docker build -t balance-bot .
docker run -d --env-file .env -v balance-data:/data balance-bot
```

## Project layout

```
bot.py                 entry point and handler registration
balance_bot/
  parsing.py           message parsing, pure functions
  ledger.py            balance records and operations (receive, spend, undo, lookup)
  storage.py           JSON storage with atomic writes and a .bak copy
  handlers.py          Telegram handlers
tests/                 pytest tests for parsing, ledger and storage
```

The parsing and balance logic have no Telegram dependency, which is why they can be tested without a bot token.

## Tests

```bash
pip install -r requirements-dev.txt
pytest
```

## Known limitations

- Names are matched fuzzily, so two people with similar names can be confused. Use `@username` when it matters.
- JSON storage is fine for a single chat or a small team, but is not meant for many concurrent users. Swapping
  `JsonStore` for SQLite would be the next step.
- Messages are in Russian only.
