"""
Orion Prime Telegram Bridge v0.2
Unit tests for bot.py.

Run:
    python -m unittest -v test_bot.py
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


# ==========================================
# TEST HELPERS
# ==========================================

def load_bot():
    """Load bot.py with mocked dependencies."""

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
        side_effect=lambda *args: (
            "command",
            args,
        )
    )

    ext.MessageHandler = MagicMock(
        side_effect=lambda *args: (
            "message",
            args,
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

    modules = {
        "dotenv": dotenv,
        "telegram": telegram,
        "telegram.ext": ext,
        "llm_client": llm,
    }

    spec = importlib.util.spec_from_file_location(
        "orion_bot_under_test",
        BOT_PATH,
    )

    module = importlib.util.module_from_spec(spec)

    environment = {
        "TELEGRAM_BOT_TOKEN": TEST_TOKEN,
        "TELEGRAM_ALLOWED_USER_ID": str(
            ALLOWED_USER_ID
        ),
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


# ==========================================
# CONFIGURATION TESTS
# ==========================================

class ConfigurationTests(unittest.TestCase):

    def test_configuration_valid(self):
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
        self.assertEqual(
            user_id,
            ALLOWED_USER_ID,
        )

    def test_configuration_rejects_invalid_values(self):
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


# ==========================================
# AUTHORIZATION TESTS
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
            self.assertFalse(
                bot.authorized(update)
            )

    def test_authorization_before_startup(self):
        bot, _, _ = load_bot()

        bot.ALLOWED_ID = None

        self.assertFalse(
            bot.authorized(fake_update())
        )


# ==========================================
# COMMAND TESTS
# ==========================================

class CommandTests(unittest.TestCase):

    def test_start(self):
        bot, _, _ = load_bot()

        update = fake_update()

        asyncio.run(
            bot.start(update, None)
        )

        update.effective_message.reply_text.assert_awaited_once()

        self.assertIn(
            "Orion Prime",
            update.effective_message.reply_text.await_args.args[0],
        )

    def test_status(self):
        bot, _, _ = load_bot()

        update = fake_update()

        asyncio.run(
            bot.status(update, None)
        )

        reply = (
            update.effective_message
            .reply_text.await_args.args[0]
        )

        self.assertIn(
            "auto:orion-prime",
            reply,
        )

        self.assertIn(
            "Orion MCP: pendiente",
            reply,
        )

    def test_reset(self):
        bot, _, _ = load_bot()

        bot.save_exchange(
            ALLOWED_USER_ID,
            "Hola",
            "Hola Arcane",
        )

        self.assertTrue(
            bot.get_history(ALLOWED_USER_ID)
        )

        update = fake_update()

        asyncio.run(
            bot.reset(update, None)
        )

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

            asyncio.run(
                handler(update, None)
            )

            update.effective_message.reply_text.assert_not_awaited()


# ==========================================
# CONVERSATION TESTS
# ==========================================

class ConversationTests(unittest.TestCase):

    def test_build_messages(self):
        bot, _, _ = load_bot()

        messages = bot.build_messages(
            ALLOWED_USER_ID,
            "Hola",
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

        history = bot.get_history(
            ALLOWED_USER_ID
        )

        self.assertEqual(
            len(history),
            12,
        )

    def test_history_is_temporary(self):
        bot, _, _ = load_bot()

        bot.save_exchange(
            ALLOWED_USER_ID,
            "Hola",
            "Hola Arcane",
        )

        self.assertEqual(
            len(bot.get_history(ALLOWED_USER_ID)),
            2,
        )

        bot.CONVERSATIONS.clear()

        self.assertEqual(
            bot.get_history(ALLOWED_USER_ID),
            [],
        )


# ==========================================
# AI MESSAGE TESTS
# ==========================================

class AIMessageTests(unittest.TestCase):

    def test_ai_response(self):
        bot, _, llm = load_bot()

        update = fake_update()

        asyncio.run(
            bot.message(update, None)
        )

        llm.generate_reply.assert_awaited_once()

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

        asyncio.run(
            bot.message(update, None)
        )

        llm.generate_reply.assert_not_awaited()

        update.effective_message.reply_text.assert_not_awaited()

    def test_input_too_long(self):
        bot, _, llm = load_bot()

        update = fake_update(
            text="A" * 4001
        )

        asyncio.run(
            bot.message(update, None)
        )

        llm.generate_reply.assert_not_awaited()

        self.assertIn(
            "demasiado largo",
            update.effective_message.reply_text.await_args.args[0],
        )

    def test_llm_error(self):
        bot, _, llm = load_bot()

        llm.generate_reply.side_effect = llm.LLMError(
            "Provider unavailable"
        )

        update = fake_update()

        asyncio.run(
            bot.message(update, None)
        )

        reply = (
            update.effective_message
            .reply_text.await_args.args[0]
        )

        self.assertIn(
            "no está disponible",
            reply,
        )

        self.assertEqual(
            bot.get_history(ALLOWED_USER_ID),
            [],
        )

    def test_invalid_llm_configuration(self):
        bot, _, llm = load_bot()

        llm.generate_reply.side_effect = ValueError(
            "Invalid configuration"
        )

        update = fake_update()

        asyncio.run(
            bot.message(update, None)
        )

        reply = (
            update.effective_message
            .reply_text.await_args.args[0]
        )

        self.assertIn(
            "configuración",
            reply,
        )

    def test_long_response_splitting(self):
        bot, _, llm = load_bot()

        llm.generate_reply.return_value = (
            "A" * 8500
        )

        update = fake_update()

        asyncio.run(
            bot.message(update, None)
        )

        self.assertEqual(
            update.effective_message.reply_text.await_count,
            3,
        )


# ==========================================
# STARTUP TESTS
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
            with patch.dict(
                sys.modules,
                {"llm_client": llm},
            ):
                bot.main()

        ext.ApplicationBuilder.return_value.token.assert_called_once_with(
            TEST_TOKEN
        )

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