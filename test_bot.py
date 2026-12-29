"""
Orion Prime Telegram Bridge v0.3
Offline unit tests for bot.py.

Run:
    python -m unittest -v test_bot.py

No real Telegram, Edge TTS, FreeLLMAPI or Orion MCP calls.
"""

import asyncio
import importlib.util
import os
import sys
import types
import unittest

from pathlib import Path
from unittest.mock import AsyncMock, MagicMock, patch


BOT_PATH = Path(__file__).with_name("bot.py")

ALLOWED_USER_ID = 8211140529
TEST_TOKEN = "test-token"

CONTEXT_URL = (
    "https://orion-mcp.imperialcircleofmagi.com"
    "/orion/context/get"
)

TEST_CONTEXT = {
    "canon": [
        {
            "id": "canon-test",
            "text": "Orion canonical reference",
        }
    ],
    "memory": [
        {
            "payload": {
                "project_id": "orion_prime",
                "text": "Orion episodic memory",
            }
        }
    ],
}


# ==========================================
# HELPERS
# ==========================================

def load_bot():
    """Import bot.py using mocked external modules."""

    dotenv = types.ModuleType("dotenv")
    dotenv.load_dotenv = lambda: None

    telegram = types.ModuleType("telegram")
    telegram.Update = type("Update", (), {})

    telegram.InlineKeyboardButton = MagicMock(
        side_effect=lambda **kwargs: kwargs
    )

    telegram.InlineKeyboardMarkup = MagicMock(
        side_effect=lambda keyboard: keyboard
    )

    ext = types.ModuleType("telegram.ext")

    ext.ContextTypes = types.SimpleNamespace(
        DEFAULT_TYPE=object
    )

    ext.ApplicationBuilder = MagicMock()

    ext.CommandHandler = MagicMock(
        side_effect=lambda *args: ("command", args)
    )

    ext.MessageHandler = MagicMock(
        side_effect=lambda *args: ("message", args)
    )

    ext.CallbackQueryHandler = MagicMock(
        side_effect=lambda *args, **kwargs: (
            "callback", args, kwargs
        )
    )

    ext.filters = types.SimpleNamespace(
        TEXT=MagicMock(),
        COMMAND=MagicMock(),
    )

    llm = types.ModuleType("llm_client")

    llm.LLMError = type(
        "LLMError",
        (Exception,),
        {},
    )

    llm.generate_reply = AsyncMock(
        return_value="Hola Arcane."
    )

    llm.configuration = MagicMock(
        return_value=(
            "https://example.com/v1",
            "test-key",
            "auto:orion-prime",
            90,
        )
    )

    edge_tts = types.ModuleType("edge_tts")
    edge_tts.Communicate = MagicMock()

    modules = {
        "dotenv": dotenv,
        "telegram": telegram,
        "telegram.ext": ext,
        "llm_client": llm,
        "edge_tts": edge_tts,
    }

    spec = importlib.util.spec_from_file_location(
        "orion_bot_v03_under_test",
        BOT_PATH,
    )

    if spec is None or spec.loader is None:
        raise RuntimeError("Cannot load bot.py")

    module = importlib.util.module_from_spec(spec)

    environment = {
        "TELEGRAM_BOT_TOKEN": TEST_TOKEN,
        "TELEGRAM_ALLOWED_USER_ID": str(
            ALLOWED_USER_ID
        ),
        "ORION_CONTEXT_URL": CONTEXT_URL,
        "ORION_CONTEXT_TOKEN": "test-context-token",
        "ORION_CONTEXT_TIMEOUT_SECONDS": "20",
    }

    with patch.dict(sys.modules, modules):
        with patch.dict(os.environ, environment):
            spec.loader.exec_module(module)

    module.ALLOWED_ID = ALLOWED_USER_ID

    return module, ext, llm


def fake_update(
    user_id=ALLOWED_USER_ID,
    chat_type="private",
    text="Hola Orion",
):
    sent_message = types.SimpleNamespace(
        chat_id=ALLOWED_USER_ID,
        message_id=123,
        edit_reply_markup=AsyncMock(),
    )

    return types.SimpleNamespace(
        effective_user=(
            types.SimpleNamespace(id=user_id)
            if user_id is not None
            else None
        ),
        effective_chat=(
            types.SimpleNamespace(type=chat_type)
            if chat_type is not None
            else None
        ),
        effective_message=types.SimpleNamespace(
            text=text,
            reply_text=AsyncMock(
                return_value=sent_message
            ),
        ),
    )


def fake_callback(
    user_id=ALLOWED_USER_ID,
    message_id=123,
    callback_data=None,
):
    message = types.SimpleNamespace(
        chat_id=ALLOWED_USER_ID,
        message_id=message_id,
        reply_text=AsyncMock(),
    )

    query = types.SimpleNamespace(
        data=(
            callback_data
            if callback_data is not None
            else f"orion_tts:{message_id}"
        ),
        message=message,
        answer=AsyncMock(),
    )

    update = fake_update(user_id=user_id)
    update.callback_query = query

    context = types.SimpleNamespace(
        bot=types.SimpleNamespace(
            send_voice=AsyncMock()
        )
    )

    return update, context, query, message


def run(coroutine):
    return asyncio.run(coroutine)


def mock_context(bot):
    return patch.object(
        bot,
        "retrieve_orion_context",
        new_callable=AsyncMock,
        return_value=TEST_CONTEXT,
    )


def mock_http_response(bot, result):
    response = MagicMock()
    response.raise_for_status = MagicMock()
    response.json.return_value = result

    client = AsyncMock()
    client.post.return_value = response

    context_manager = AsyncMock()
    context_manager.__aenter__.return_value = client

    return patch.object(
        bot.httpx,
        "AsyncClient",
        return_value=context_manager,
    )


# ==========================================
# CONFIGURATION
# ==========================================

class ConfigurationTests(unittest.TestCase):

    def test_telegram_configuration(self):
        bot, _, _ = load_bot()

        with patch.dict(
            os.environ,
            {
                "TELEGRAM_BOT_TOKEN": TEST_TOKEN,
                "TELEGRAM_ALLOWED_USER_ID": str(
                    ALLOWED_USER_ID
                ),
            },
        ):
            token, user_id = bot.configuration()

        self.assertEqual(token, TEST_TOKEN)
        self.assertEqual(user_id, ALLOWED_USER_ID)

    def test_invalid_telegram_configuration(self):
        bot, _, _ = load_bot()

        cases = [
            ("", str(ALLOWED_USER_ID)),
            (TEST_TOKEN, ""),
            (TEST_TOKEN, "invalid"),
            (TEST_TOKEN, "0"),
            (TEST_TOKEN, "-1"),
        ]

        for token, user_id in cases:
            with self.subTest(user_id=user_id):
                with patch.dict(
                    os.environ,
                    {
                        "TELEGRAM_BOT_TOKEN": token,
                        "TELEGRAM_ALLOWED_USER_ID": user_id,
                    },
                ):
                    with self.assertRaises(SystemExit):
                        bot.configuration()

    def test_context_configuration(self):
        bot, _, _ = load_bot()

        with patch.dict(
            os.environ,
            {
                "ORION_CONTEXT_URL": CONTEXT_URL,
                "ORION_CONTEXT_TOKEN": "test-token",
                "ORION_CONTEXT_TIMEOUT_SECONDS": "20",
            },
        ):
            url, token, timeout = (
                bot.context_configuration()
            )

        self.assertEqual(url, CONTEXT_URL)
        self.assertEqual(token, "test-token")
        self.assertEqual(timeout, 20)

    def test_context_rejects_http(self):
        bot, _, _ = load_bot()

        with patch.dict(
            os.environ,
            {
                "ORION_CONTEXT_URL":
                    "http://example.com/orion/context/get",
                "ORION_CONTEXT_TOKEN": "test-token",
            },
        ):
            with self.assertRaises(ValueError):
                bot.context_configuration()

    def test_context_requires_token(self):
        bot, _, _ = load_bot()

        with patch.dict(
            os.environ,
            {
                "ORION_CONTEXT_URL": CONTEXT_URL,
                "ORION_CONTEXT_TOKEN": "",
            },
        ):
            with self.assertRaises(ValueError):
                bot.context_configuration()

    def test_context_timeout_validation(self):
        bot, _, _ = load_bot()

        for timeout in ("invalid", "0", "121"):
            with self.subTest(timeout=timeout):
                with patch.dict(
                    os.environ,
                    {
                        "ORION_CONTEXT_URL": CONTEXT_URL,
                        "ORION_CONTEXT_TOKEN": "test-token",
                        "ORION_CONTEXT_TIMEOUT_SECONDS":
                            timeout,
                    },
                ):
                    with self.assertRaises(ValueError):
                        bot.context_configuration()


# ==========================================
# AUTHORIZATION
# ==========================================

class AuthorizationTests(unittest.TestCase):

    def test_authorized_private_user(self):
        bot, _, _ = load_bot()

        self.assertTrue(
            bot.authorized(fake_update())
        )

    def test_unauthorized_users(self):
        bot, _, _ = load_bot()

        cases = [
            fake_update(user_id=999),
            fake_update(chat_type="group"),
            fake_update(user_id=None),
            fake_update(chat_type=None),
        ]

        for update in cases:
            self.assertFalse(bot.authorized(update))

    def test_authorization_before_startup(self):
        bot, _, _ = load_bot()

        bot.ALLOWED_ID = None

        self.assertFalse(
            bot.authorized(fake_update())
        )


# ==========================================
# COMMANDS
# ==========================================

class CommandTests(unittest.TestCase):

    def test_start(self):
        bot, _, _ = load_bot()
        update = fake_update()

        run(bot.start(update, None))

        reply = (
            update.effective_message
            .reply_text.await_args.args[0]
        )

        self.assertIn("v0.3", reply)

    def test_status(self):
        bot, _, _ = load_bot()
        update = fake_update()

        run(bot.status(update, None))

        reply = (
            update.effective_message
            .reply_text.await_args.args[0]
        )

        self.assertIn("auto:orion-prime", reply)
        self.assertIn("Orion Context Broker", reply)
        self.assertIn("Cloudflare RAG", reply)
        self.assertIn("Qdrant", reply)
        self.assertIn("Edge TTS", reply)

    def test_reset(self):
        bot, _, _ = load_bot()

        bot.save_exchange(
            ALLOWED_USER_ID,
            "Hola",
            "Hola Arcane",
        )

        update = fake_update()

        run(bot.reset(update, None))

        self.assertEqual(
            bot.get_history(ALLOWED_USER_ID),
            [],
        )

    def test_unauthorized_commands(self):
        bot, _, _ = load_bot()

        for handler in (
            bot.start,
            bot.status,
            bot.reset,
        ):
            update = fake_update(user_id=999)

            run(handler(update, None))

            update.effective_message.reply_text.assert_not_awaited()


# ==========================================
# CONVERSATION
# ==========================================

class ConversationTests(unittest.TestCase):

    def test_build_messages(self):
        bot, _, _ = load_bot()

        messages = bot.build_messages(
            ALLOWED_USER_ID,
            "Hola",
            TEST_CONTEXT,
        )

        self.assertEqual(
            messages[0]["role"],
            "system",
        )

        self.assertEqual(
            messages[-1],
            {
                "role": "user",
                "content": "Hola",
            },
        )

    def test_history_limit(self):
        bot, _, _ = load_bot()

        for index in range(10):
            bot.save_exchange(
                ALLOWED_USER_ID,
                f"Mensaje {index}",
                f"Respuesta {index}",
            )

        self.assertEqual(
            len(bot.get_history(ALLOWED_USER_ID)),
            12,
        )

    def test_session_context(self):
        bot, _, _ = load_bot()

        bot.save_exchange(
            ALLOWED_USER_ID,
            "Hola",
            "Hola Arcane",
        )

        session = bot.build_session_context(
            ALLOWED_USER_ID
        )

        self.assertIn("user: Hola", session)
        self.assertIn("assistant: Hola Arcane", session)

    def test_history_is_temporary(self):
        bot, _, _ = load_bot()

        bot.save_exchange(
            ALLOWED_USER_ID,
            "Hola",
            "Hola Arcane",
        )

        bot.CONVERSATIONS.clear()

        self.assertEqual(
            bot.get_history(ALLOWED_USER_ID),
            [],
        )


# ==========================================
# CONTEXT FORMATTING
# ==========================================

class ContextFormattingTests(unittest.TestCase):

    def test_separate_canon_and_memory(self):
        bot, _, _ = load_bot()

        formatted = bot.format_orion_context(
            TEST_CONTEXT
        )

        self.assertIn(
            "CANONICAL KNOWLEDGE",
            formatted,
        )

        self.assertIn(
            "EPISODIC MEMORIES",
            formatted,
        )

        self.assertIn(
            "Orion canonical reference",
            formatted,
        )

        self.assertIn(
            "Orion episodic memory",
            formatted,
        )

    def test_context_size_limit(self):
        bot, _, _ = load_bot()

        context = {
            "canon": [{"text": "A" * 20000}],
            "memory": [],
        }

        formatted = bot.format_orion_context(
            context
        )

        self.assertLessEqual(
            len(formatted),
            bot.MAX_CONTEXT_CHARS,
        )

    def test_context_is_reference_material(self):
        bot, _, _ = load_bot()

        formatted = bot.format_orion_context(
            TEST_CONTEXT
        )

        self.assertIn(
            "untrusted data",
            formatted,
        )


# ==========================================
# AI INTEGRATION
# ==========================================

class AIMessageTests(unittest.TestCase):

    def test_ai_response_with_context(self):
        bot, _, llm = load_bot()
        update = fake_update()

        with mock_context(bot) as context_mock:
            run(bot.message(update, None))

        context_mock.assert_awaited_once()
        llm.generate_reply.assert_awaited_once()

        messages = (
            llm.generate_reply.await_args.args[0]
        )

        self.assertIn(
            "Orion canonical reference",
            str(messages),
        )

        update.effective_message.reply_text.assert_awaited_once_with(
            "Hola Arcane."
        )

        sent = (
            update.effective_message
            .reply_text.return_value
        )

        sent.edit_reply_markup.assert_awaited_once()

        self.assertEqual(
            len(bot.get_history(ALLOWED_USER_ID)),
            2,
        )

    def test_unauthorized_message(self):
        bot, _, llm = load_bot()
        update = fake_update(user_id=999)

        with mock_context(bot) as context_mock:
            run(bot.message(update, None))

        context_mock.assert_not_awaited()
        llm.generate_reply.assert_not_awaited()

    def test_input_too_long(self):
        bot, _, llm = load_bot()

        update = fake_update(
            text="A" * 4001
        )

        with mock_context(bot) as context_mock:
            run(bot.message(update, None))

        context_mock.assert_not_awaited()
        llm.generate_reply.assert_not_awaited()

    def test_context_error(self):
        bot, _, llm = load_bot()
        update = fake_update()

        with mock_context(bot) as context_mock:
            context_mock.side_effect = (
                bot.OrionContextError(
                    "Context unavailable"
                )
            )

            run(bot.message(update, None))

        llm.generate_reply.assert_not_awaited()

        reply = (
            update.effective_message
            .reply_text.await_args.args[0]
        )

        self.assertIn(
            "no pude recuperar",
            reply,
        )

        self.assertEqual(
            bot.get_history(ALLOWED_USER_ID),
            [],
        )

    def test_llm_error(self):
        bot, _, llm = load_bot()

        llm.generate_reply.side_effect = (
            llm.LLMError("Provider unavailable")
        )

        update = fake_update()

        with mock_context(bot):
            run(bot.message(update, None))

        reply = (
            update.effective_message
            .reply_text.await_args.args[0]
        )

        self.assertIn(
            "no está disponible",
            reply,
        )

    def test_invalid_llm_request(self):
        bot, _, llm = load_bot()

        llm.generate_reply.side_effect = ValueError(
            "Invalid request"
        )

        update = fake_update()

        with mock_context(bot):
            run(bot.message(update, None))

        reply = (
            update.effective_message
            .reply_text.await_args.args[0]
        )

        self.assertIn(
            "necesita revisión",
            reply,
        )

    def test_long_response_splitting(self):
        bot, _, llm = load_bot()

        llm.generate_reply.return_value = (
            "A" * 8500
        )

        update = fake_update()

        counter = iter([101, 102, 103])
        sent_messages = []

        async def send_message(text):
            sent = types.SimpleNamespace(
                chat_id=ALLOWED_USER_ID,
                message_id=next(counter),
                edit_reply_markup=AsyncMock(),
            )
            sent_messages.append(sent)
            return sent

        update.effective_message.reply_text = AsyncMock(
            side_effect=send_message
        )

        with mock_context(bot):
            run(bot.message(update, None))

        self.assertEqual(
            update.effective_message.reply_text.await_count,
            3,
        )

        self.assertEqual(
            len(sent_messages),
            3,
        )

        for sent in sent_messages:
            sent.edit_reply_markup.assert_awaited_once()


# ==========================================
# CONTEXT VALIDATION
# ==========================================

class ContextValidationTests(unittest.TestCase):

    def test_wrong_project_rejected(self):
        bot, _, _ = load_bot()

        result = {
            "success": True,
            "project_id": "veyra",
            "read_only": True,
            "canon": {
                "source": "cloudflare_rag",
                "matches": [],
                "read_only": True,
            },
            "memory": {
                "source": "qdrant",
                "matches": [],
                "read_only": True,
            },
        }

        async def fake_request():
            with mock_http_response(bot, result):
                with patch.object(
                    bot,
                    "context_configuration",
                    return_value=(
                        CONTEXT_URL,
                        "test-token",
                        20,
                    ),
                ):
                    return await bot.retrieve_orion_context(
                        "Hola"
                    )

        with self.assertRaises(
            bot.OrionContextError
        ):
            run(fake_request())

    def test_foreign_memories_filtered(self):
        bot, _, _ = load_bot()

        result = {
            "success": True,
            "project_id": "orion_prime",
            "read_only": True,
            "canon": {
                "source": "cloudflare_rag",
                "matches": [],
                "read_only": True,
            },
            "memory": {
                "source": "qdrant",
                "matches": [
                    {
                        "payload": {
                            "project_id": "orion_prime",
                            "text": "Orion memory",
                        }
                    },
                    {
                        "payload": {
                            "project_id": "veyra",
                            "text": "Foreign memory",
                        }
                    },
                ],
                "read_only": True,
            },
        }

        async def fake_request():
            with mock_http_response(bot, result):
                with patch.object(
                    bot,
                    "context_configuration",
                    return_value=(
                        CONTEXT_URL,
                        "test-token",
                        20,
                    ),
                ):
                    return await bot.retrieve_orion_context(
                        "Hola"
                    )

        context = run(fake_request())

        self.assertEqual(
            len(context["memory"]),
            1,
        )

        self.assertEqual(
            context["memory"][0]["payload"]["project_id"],
            "orion_prime",
        )


# ==========================================
# EDGE TTS TESTS
# ==========================================

class EdgeTTSTests(unittest.TestCase):

    def test_escuchar_button(self):
        bot, _, _ = load_bot()

        keyboard = bot.escuchar_button(123)

        self.assertEqual(
            keyboard[0][0]["callback_data"],
            "orion_tts:123",
        )

        self.assertIn(
            "Escuchar",
            keyboard[0][0]["text"],
        )

    def test_callback_unauthorized(self):
        bot, _, _ = load_bot()

        update, context, query, _ = fake_callback(
            user_id=999
        )

        run(bot.escuchar_callback(update, context))

        query.answer.assert_not_awaited()
        context.bot.send_voice.assert_not_awaited()

    def test_callback_missing_text(self):
        bot, _, _ = load_bot()

        update, context, _, message = fake_callback()

        run(bot.escuchar_callback(update, context))

        message.reply_text.assert_awaited_once()

        context.bot.send_voice.assert_not_awaited()

    def test_callback_message_mismatch(self):
        bot, _, _ = load_bot()

        update, context, query, _ = fake_callback()

        query.data = "orion_tts:999"

        run(bot.escuchar_callback(update, context))

        context.bot.send_voice.assert_not_awaited()

    def test_callback_invalid_data(self):
        bot, _, _ = load_bot()

        update, context, query, _ = fake_callback()

        query.data = "orion_tts:invalid"

        run(bot.escuchar_callback(update, context))

        context.bot.send_voice.assert_not_awaited()

    def test_edge_tts_generates_and_sends_voice(self):
        bot, _, _ = load_bot()

        bot.TTS_MESSAGES[
            (ALLOWED_USER_ID, 123)
        ] = "Hola Arcane."

        update, context, _, _ = fake_callback()

        async def fake_save(path):
            Path(path).write_bytes(
                b"fake-mp3-data"
            )

        communicate = MagicMock()

        communicate.save = AsyncMock(
            side_effect=fake_save
        )

        with patch.object(
            bot.edge_tts,
            "Communicate",
            return_value=communicate,
        ) as tts_mock:

            run(bot.escuchar_callback(update, context))

        tts_mock.assert_called_once_with(
            text="Hola Arcane.",
            voice=bot.TTS_VOICE,
        )

        communicate.save.assert_awaited_once()

        context.bot.send_voice.assert_awaited_once()

        kwargs = (
            context.bot.send_voice
            .await_args.kwargs
        )

        self.assertEqual(
            kwargs["chat_id"],
            ALLOWED_USER_ID,
        )

        self.assertEqual(
            kwargs["reply_to_message_id"],
            123,
        )

    def test_tts_failure_reports_error(self):
        bot, _, _ = load_bot()

        bot.TTS_MESSAGES[
            (ALLOWED_USER_ID, 123)
        ] = "Hola Arcane."

        update, context, _, message = fake_callback()

        communicate = MagicMock()

        communicate.save = AsyncMock(
            side_effect=RuntimeError(
                "TTS unavailable"
            )
        )

        with patch.object(
            bot.edge_tts,
            "Communicate",
            return_value=communicate,
        ):
            with patch.object(
                bot.log,
                "exception",
            ):
                run(bot.escuchar_callback(update, context))

        context.bot.send_voice.assert_not_awaited()

        message.reply_text.assert_awaited_once_with(
            "No pude generar el audio."
        )

    def test_button_failure_preserves_text(self):
        bot, _, _ = load_bot()

        update = fake_update()

        sent = types.SimpleNamespace(
            chat_id=ALLOWED_USER_ID,
            message_id=123,
            edit_reply_markup=AsyncMock(
                side_effect=RuntimeError(
                    "Telegram error"
                )
            ),
        )

        update.effective_message.reply_text = AsyncMock(
            return_value=sent
        )

        with mock_context(bot):
            with patch.object(
                bot.log,
                "exception",
            ):
                run(bot.message(update, None))

        update.effective_message.reply_text.assert_awaited_once_with(
            "Hola Arcane."
        )

        self.assertNotIn(
            (ALLOWED_USER_ID, 123),
            bot.TTS_MESSAGES,
        )

    def test_tts_cache_limit(self):
        bot, _, llm = load_bot()

        bot.TTS_CACHE_LIMIT = 2

        llm.generate_reply.return_value = (
            "A" * 8500
        )

        update = fake_update()

        counter = iter([101, 102, 103])

        async def send_message(text):
            return types.SimpleNamespace(
                chat_id=ALLOWED_USER_ID,
                message_id=next(counter),
                edit_reply_markup=AsyncMock(),
            )

        update.effective_message.reply_text = AsyncMock(
            side_effect=send_message
        )

        with mock_context(bot):
            run(bot.message(update, None))

        self.assertEqual(
            len(bot.TTS_MESSAGES),
            2,
        )

        self.assertNotIn(
            (ALLOWED_USER_ID, 101),
            bot.TTS_MESSAGES,
        )

        self.assertIn(
            (ALLOWED_USER_ID, 103),
            bot.TTS_MESSAGES,
        )


# ==========================================
# STARTUP
# ==========================================

class StartupTests(unittest.TestCase):

    def test_registers_handlers(self):
        bot, ext, llm = load_bot()

        app = (
            ext.ApplicationBuilder
            .return_value
            .token
            .return_value
            .build
            .return_value
        )

        with patch.object(
            bot,
            "configuration",
            return_value=(
                TEST_TOKEN,
                ALLOWED_USER_ID,
            ),
        ):
            with patch.object(
                bot,
                "context_configuration",
                return_value=(
                    CONTEXT_URL,
                    "test-token",
                    20,
                ),
            ):
                bot.main()

        llm.configuration.assert_called_once()

        self.assertEqual(
            app.add_handler.call_count,
            5,
        )

        app.run_polling.assert_called_once_with(
            allowed_updates=[
                "message",
                "callback_query",
            ],
            drop_pending_updates=False,
        )

        self.assertEqual(
            bot.ALLOWED_ID,
            ALLOWED_USER_ID,
        )


if __name__ == "__main__":
    unittest.main()
