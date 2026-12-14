import asyncio
import logging
import os

from telegram import Update
from telegram.constants import ChatAction
from telegram.error import NetworkError
from telegram.ext import ApplicationBuilder, CommandHandler, ContextTypes, MessageHandler, filters

from medirag import config, models  # config loads .env
from medirag.graph import ask

logging.basicConfig(level=logging.INFO, format="%(asctime)s | %(levelname)s | %(message)s")
logging.getLogger("httpx").setLevel(logging.WARNING)  # its request URLs contain the bot token
logger = logging.getLogger("medirag")

MAX_QUESTION = 500
TELEGRAM_LIMIT = 4096

HELP = (
    "Ask me about common conditions across hospital departments, medicines, first aid or the sample clinic.\n"
    "Authorised staff can also ask about synthetic patient records, e.g. \"allergies of MRN1001\".\n\n"
    "Just type your question, or use:\n"
    "/ask <question> - ask something\n"
    "/sources - show the exact source text behind my last answer\n"
    "/clear - forget our conversation\n"
    "/whoami - show your Telegram ID (needed for record access)\n"
    "/help - show this help\n\n"
    "I answer only from my documents and cite them. If they don't cover it, I say so.\n"
    f"In an emergency call {config.EMERGENCY_NUMBER}."
)


async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    name = update.effective_user.first_name or "there"
    await update.message.reply_text(f"Hi {name}! I'm MediRAG, a medical information bot.\n\n{HELP}")


async def help_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.message.reply_text(HELP)


async def answer(update: Update, context: ContextTypes.DEFAULT_TYPE, question: str):
    if len(question) > MAX_QUESTION:
        await update.message.reply_text(f"Please keep questions under {MAX_QUESTION} characters.")
        return
    try:
        await update.message.chat.send_action(ChatAction.TYPING)
        # Models are blocking; a thread keeps the bot responsive. user_data lives in memory only.
        allowed = update.effective_user.id in config.RECORD_USERS
        result = await asyncio.to_thread(ask, question, context.user_data.get("previous", ""), allowed)
        context.user_data["previous"] = result.get("query", context.user_data.get("previous", ""))
        context.user_data["citations"] = result.get("citations", [])
        # Questions are health data, so only the outcome is logged.
        logger.info("status=%s rejected_claims=%s", result["status"], result.get("rejected", 0))
        await update.message.reply_text(result["answer"][:TELEGRAM_LIMIT])
    except Exception:
        logger.exception("Failed to answer")
        await update.message.reply_text(
            f"Sorry, something went wrong. If this is urgent, call {config.EMERGENCY_NUMBER}.")


async def ask_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    question = " ".join(context.args).strip()
    if not question:
        await update.message.reply_text("Example: /ask What is the adult dose of cetirizine?")
        return
    await answer(update, context, question)


async def text_message(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await answer(update, context, update.message.text.strip())


async def sources(update: Update, context: ContextTypes.DEFAULT_TYPE):
    citations = context.user_data.get("citations")
    if not citations:
        await update.message.reply_text("No sources yet. Ask a question first.")
        return
    text = "\n\n".join(
        f"[{c['n']}] {c['title']} › {c['section']}\n" + "\n".join(f"\"{q}\"" for q in c["quotes"])
        for c in citations)
    await update.message.reply_text(text[:TELEGRAM_LIMIT])


async def clear(update: Update, context: ContextTypes.DEFAULT_TYPE):
    context.user_data.clear()
    await update.message.reply_text("Conversation cleared.")


async def whoami(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.message.reply_text(f"Your Telegram ID is {update.effective_user.id}")


async def unknown(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.message.reply_text("I don't recognize that command. Use /help.")


async def on_error(update: object, context: ContextTypes.DEFAULT_TYPE):
    if isinstance(context.error, NetworkError):
        logger.warning("Network problem talking to Telegram, will retry: %s", context.error)
    else:
        logger.error("Unhandled error", exc_info=context.error)


def main():
    token = os.getenv("TELEGRAM_BOT_TOKEN")
    if not token:
        raise SystemExit("TELEGRAM_BOT_TOKEN is not set. Copy .env.example to .env and add your token.")
    if not config.DB_PATH.exists():
        raise SystemExit("No index found. Run: python ingest.py")

    models.warm_up()
    app = ApplicationBuilder().token(token).build()
    for command, handler in [("start", start), ("help", help_cmd), ("ask", ask_cmd),
                             ("sources", sources), ("clear", clear), ("whoami", whoami)]:
        app.add_handler(CommandHandler(command, handler))
    app.add_handler(MessageHandler(filters.UpdateType.MESSAGE & filters.TEXT & ~filters.COMMAND, text_message))
    app.add_handler(MessageHandler(filters.COMMAND, unknown))
    app.add_error_handler(on_error)
    logger.info("Bot running")
    app.run_polling(allowed_updates=[Update.MESSAGE])


if __name__ == "__main__":
    main()
