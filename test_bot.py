"""
Orion Prime Telegram Bridge v0.3
Offline unit tests for bot.py.

Run:
    python -m unittest -v test_bot.py

No real Telegram, FreeLLMAPI or Orion MCP calls.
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

    modules = {
        "dotenv": dotenv,
        "telegram": telegram,
        "telegram.ext": ext,
        "llm_client": llm,
    }

    spec = importlib.util.spec_from_file_location(
        "orion_bot_v03_under_test",
        BOT_PATH,
    )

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
            reply_text=AsyncMock(),
        ),
    )


def run(coroutine):
    return asyncio.run(coroutine)


def mock_context(bot):
    return patch.object(
        bot,
        "retrieve_orion_context",
        new_callable=AsyncMock,
        return_value=TEST_CONTEXT,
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

        with mock_context(bot):
            run(bot.message(update, None))

        self.assertEqual(
            update.effective_message.reply_text.await_count,
            3,
        )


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
            request = MagicMock()
            request.raise_for_status = MagicMock()
            request.json.return_value = result

            client = AsyncMock()
            client.post.return_value = request

            context_manager = AsyncMock()
            context_manager.__aenter__.return_value = client

            with patch.object(
                bot.httpx,
                "AsyncClient",
                return_value=context_manager,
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
            response = MagicMock()
            response.raise_for_status = MagicMock()
            response.json.return_value = result

            client = AsyncMock()
            client.post.return_value = response

            context_manager = AsyncMock()
            context_manager.__aenter__.return_value = client

            with patch.object(
                bot.httpx,
                "AsyncClient",
                return_value=context_manager,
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
            4,
        )

        app.run_polling.assert_called_once_with(
            allowed_updates=["message"],
            drop_pending_updates=False,
        )

        self.assertEqual(
            bot.ALLOWED_ID,
            ALLOWED_USER_ID,
        )


if __name__ == "__main__":
    unittest.main()