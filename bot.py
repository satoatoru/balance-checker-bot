"""Entry point: python bot.py"""

import logging
import os

from dotenv import load_dotenv
from telegram.ext import Application, CommandHandler, MessageHandler, filters

from balance_bot import handlers
from balance_bot.storage import JsonStore


def main() -> None:
    load_dotenv()
    logging.basicConfig(
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
        level=os.environ.get("LOG_LEVEL", "INFO").upper(),
    )

    token = os.environ.get("BOT_TOKEN")
    if not token:
        raise SystemExit("BOT_TOKEN is not set. Copy .env.example to .env and fill it in.")

    app = Application.builder().token(token).build()
    app.bot_data["store"] = JsonStore(
        os.environ.get("BALANCE_DATA_FILE", "data/balances.json")
    )

    app.add_handler(CommandHandler(["start", "help"], handlers.cmd_help))
    app.add_handler(CommandHandler("history", handlers.cmd_history))
    app.add_handler(CommandHandler("balance", handlers.cmd_balance))
    app.add_handler(CommandHandler("users", handlers.cmd_users))
    app.add_handler(CommandHandler("cancel", handlers.cmd_cancel))
    app.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, handlers.handle_message))

    logging.getLogger(__name__).info("Bot started")
    app.run_polling()


if __name__ == "__main__":
    main()
