"""Orion Prime Telegram Bridge: private long-polling bootstrap."""
import logging
import os
from dotenv import load_dotenv
from telegram import Update
from telegram.ext import ApplicationBuilder, CommandHandler, ContextTypes, MessageHandler, filters

load_dotenv()
logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
logging.getLogger("httpx").setLevel(logging.WARNING)
log = logging.getLogger("orion_telegram")
ALLOWED_ID = None

def configuration():
    token = os.getenv("TELEGRAM_BOT_TOKEN", "").strip()
    allowed = os.getenv("TELEGRAM_ALLOWED_USER_ID", "").strip()
    if not token or not allowed.isdigit() or int(allowed) <= 0:
        raise SystemExit("Configura TELEGRAM_BOT_TOKEN y TELEGRAM_ALLOWED_USER_ID en .env")
    return token, int(allowed)

def authorized(update: Update) -> bool:
    user, chat = update.effective_user, update.effective_chat
    return bool(ALLOWED_ID is not None and user and chat and user.id == ALLOWED_ID and chat.type == "private")

async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not authorized(update):
        return
    await update.effective_message.reply_text("Orion Prime: puente privado de Telegram activo. La conexion al modelo, al canon MCP y a la memoria aun esta pendiente. Usa /status para comprobar el estado.")

async def status(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not authorized(update):
        return
    await update.effective_message.reply_text("Telegram: conectado\nAcceso privado: activo\nModelo IA: pendiente\nOrion MCP: pendiente\nMemoria episodica: pendiente\nTTS: pendiente")

async def message(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not authorized(update):
        return
    await update.effective_message.reply_text("He recibido tu mensaje. Todavia no estoy conectado al motor de Orion. No generare respuestas fingiendo consultar el canon.")

def main():
    global ALLOWED_ID
    token, ALLOWED_ID = configuration()
    app = ApplicationBuilder().token(token).build()
    app.add_handler(CommandHandler("start", start))
    app.add_handler(CommandHandler("status", status))
    app.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, message))
    log.info("Iniciando puente privado por long polling")
    app.run_polling(allowed_updates=["message"], drop_pending_updates=False)

if __name__ == "__main__":
    main()
