"""
Orion Prime Telegram Bridge v0.2

Private Telegram bot with FreeLLMAPI integration.

Model: auto:orion-prime
Inference: External HTTPS API
Orion MCP: Not integrated
Qdrant: Not integrated
TTS: Not integrated
"""

import logging
import os

from dotenv import load_dotenv

from telegram import Update
from telegram.ext import (
    ApplicationBuilder,
    CommandHandler,
    ContextTypes,
    MessageHandler,
    filters,
)

from llm_client import generate_reply, LLMError


# ==========================================
# ENVIRONMENT
# ==========================================

load_dotenv()

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s %(levelname)s %(message)s",
)

logging.getLogger("httpx").setLevel(logging.WARNING)

log = logging.getLogger("orion_telegram")


# ==========================================
# CONFIGURATION
# ==========================================

ALLOWED_ID = None

MAX_INPUT_CHARS = 4000
MAX_HISTORY_MESSAGES = 12
MAX_TELEGRAM_MESSAGE = 4000

SYSTEM_PROMPT = (
    "You are Orion Prime, a conversational AI character "
    "operating through a private Telegram interface. "
    "Communicate naturally in Spanish unless the user "
    "requests another language. "
    "Be attentive, thoughtful, coherent, and direct. "
    "Do not claim to have accessed Orion MCP, "
    "Cloudflare RAG, Qdrant, or canonical documents "
    "unless those integrations are actually available. "
    "Do not invent canonical facts about Orion Prime. "
    "When canonical information is unavailable, "
    "acknowledge that limitation."
)

# Temporary conversation history.
# Stored only in process memory.
# Lost when the container restarts.

CONVERSATIONS = {}


def configuration():
    token = os.getenv(
        "TELEGRAM_BOT_TOKEN", ""
    ).strip()

    allowed = os.getenv(
        "TELEGRAM_ALLOWED_USER_ID", ""
    ).strip()

    if (
        not token
        or not allowed.isdigit()
        or int(allowed) <= 0
    ):
        raise SystemExit(
            "Configura TELEGRAM_BOT_TOKEN y "
            "TELEGRAM_ALLOWED_USER_ID."
        )

    return token, int(allowed)


# ==========================================
# AUTHORIZATION
# ==========================================

def authorized(update: Update) -> bool:
    user = update.effective_user
    chat = update.effective_chat

    return bool(
        ALLOWED_ID is not None
        and user is not None
        and chat is not None
        and user.id == ALLOWED_ID
        and chat.type == "private"
    )


# ==========================================
# CONVERSATION
# ==========================================

def get_history(user_id: int):
    return CONVERSATIONS.setdefault(
        user_id, []
    )


def build_messages(user_id: int, text: str):
    history = get_history(user_id)

    return [
        {
            "role": "system",
            "content": SYSTEM_PROMPT,
        },
        *history,
        {
            "role": "user",
            "content": text,
        },
    ]


def save_exchange(
    user_id: int,
    user_text: str,
    assistant_text: str,
):
    history = get_history(user_id)

    history.append({
        "role": "user",
        "content": user_text,
    })

    history.append({
        "role": "assistant",
        "content": assistant_text,
    })

    CONVERSATIONS[user_id] = history[
        -MAX_HISTORY_MESSAGES:
    ]


# ==========================================
# TELEGRAM COMMANDS
# ==========================================

async def start(
    update: Update,
    context: ContextTypes.DEFAULT_TYPE,
):
    if not authorized(update):
        return

    await update.effective_message.reply_text(
        "Orion Prime: Telegram Bridge v0.2.\n\n"
        "Puedes conversar conmigo mediante "
        "FreeLLMAPI.\n\n"
        "Comandos disponibles:\n"
        "/start - Iniciar\n"
        "/status - Estado del puente\n"
        "/reset - Limpiar contexto temporal"
    )


async def status(
    update: Update,
    context: ContextTypes.DEFAULT_TYPE,
):
    if not authorized(update):
        return

    await update.effective_message.reply_text(
        "Orion Prime Telegram Bridge v0.2\n\n"
        "Telegram: conectado\n"
        "Acceso privado: activo\n"
        "Modelo configurado: auto:orion-prime\n"
        "Proveedor: FreeLLMAPI\n"
        "Orion MCP: pendiente\n"
        "Memoria Qdrant: pendiente\n"
        "TTS: pendiente"
    )


async def reset(
    update: Update,
    context: ContextTypes.DEFAULT_TYPE,
):
    if not authorized(update):
        return

    CONVERSATIONS.pop(
        update.effective_user.id,
        None,
    )

    await update.effective_message.reply_text(
        "Contexto temporal eliminado. "
        "Podemos comenzar una conversación nueva."
    )


# ==========================================
# AI MESSAGE HANDLER
# ==========================================

async def message(
    update: Update,
    context: ContextTypes.DEFAULT_TYPE,
):
    if not authorized(update):
        return

    incoming = update.effective_message

    if incoming is None:
        return

    text = (incoming.text or "").strip()

    if not text:
        return

    if len(text) > MAX_INPUT_CHARS:
        await incoming.reply_text(
            "Tu mensaje es demasiado largo. "
            "Por favor, utiliza menos de "
            f"{MAX_INPUT_CHARS} caracteres."
        )
        return

    user_id = update.effective_user.id

    messages = build_messages(
        user_id,
        text,
    )

    try:
        response = await generate_reply(
            messages
        )

    except LLMError as exc:
        log.warning(
            "FreeLLMAPI unavailable: %s",
            exc,
        )

        await incoming.reply_text(
            "Arcane, el servicio de inteligencia "
            "no está disponible en este momento. "
            "Podemos intentarlo nuevamente después."
        )
        return

    except ValueError as exc:
        log.warning(
            "Invalid LLM configuration or request: %s",
            exc,
        )

        await incoming.reply_text(
            "La configuración del modelo necesita "
            "revisión. No se ha generado una respuesta."
        )
        return

    if not isinstance(response, str) or not response.strip():
        await incoming.reply_text(
            "El modelo no devolvió una respuesta válida."
        )
        return

    response = response.strip()

    save_exchange(
        user_id,
        text,
        response,
    )

    # Telegram messages have length limits.
    # Split long responses into smaller messages.

    for position in range(
        0,
        len(response),
        MAX_TELEGRAM_MESSAGE,
    ):
        chunk = response[
            position:
            position + MAX_TELEGRAM_MESSAGE
        ]

        await incoming.reply_text(chunk)


# ==========================================
# APPLICATION STARTUP
# ==========================================

def main():
    global ALLOWED_ID

    token, allowed_id = configuration()

    ALLOWED_ID = allowed_id

    # Validate LLM configuration before polling.
    from llm_client import configuration as llm_configuration

    try:
        llm_configuration()
    except ValueError as exc:
        raise SystemExit(
            "Configuración FreeLLMAPI inválida: "
            f"{exc}"
        ) from exc

    app = (
        ApplicationBuilder()
        .token(token)
        .build()
    )

    app.add_handler(
        CommandHandler("start", start)
    )

    app.add_handler(
        CommandHandler("status", status)
    )

    app.add_handler(
        CommandHandler("reset", reset)
    )

    app.add_handler(
        MessageHandler(
            filters.TEXT & ~filters.COMMAND,
            message,
        )
    )

    log.info(
        "Iniciando Orion Telegram Bridge v0.2"
    )

    app.run_polling(
        allowed_updates=["message"],
        drop_pending_updates=False,
    )


if __name__ == "__main__":
    main()
