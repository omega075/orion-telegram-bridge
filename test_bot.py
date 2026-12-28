"""Pruebas aisladas para bot.py."""
import asyncio
import importlib.util
import os
from pathlib import Path
import sys
import types
import unittest
from unittest.mock import AsyncMock, MagicMock, patch
BOT_PATH = Path(__file__).with_name("bot.py")
ALLOWED_USER_ID = 8211140529

def load_bot(token="test-token", user_id="8211140529"):
    dotenv = types.ModuleType("dotenv")
    dotenv.load_dotenv = lambda: None
    telegram = types.ModuleType("telegram")
    telegram.Update = type("Update", (), {})
    ext = types.ModuleType("telegram.ext")
    ext.ContextTypes = types.SimpleNamespace(DEFAULT_TYPE=object)
    ext.ApplicationBuilder = MagicMock()
    ext.CommandHandler = MagicMock(side_effect=lambda *args: ("command", args))
    ext.MessageHandler = MagicMock(side_effect=lambda *args: ("message", args))
    ext.filters = types.SimpleNamespace(TEXT=MagicMock(), COMMAND=MagicMock())
    modules = {"dotenv": dotenv, "telegram": telegram, "telegram.ext": ext}
    spec = importlib.util.spec_from_file_location("orion_bot_under_test", BOT_PATH)
    module = importlib.util.module_from_spec(spec)
    with patch.dict(sys.modules, modules), patch.dict(os.environ, {"TELEGRAM_BOT_TOKEN": token, "TELEGRAM_ALLOWED_USER_ID": user_id}):
        spec.loader.exec_module(module)
    return module, ext

def fake_update(user_id=ALLOWED_USER_ID, chat_type="private"):
    return types.SimpleNamespace(
        effective_user=types.SimpleNamespace(id=user_id) if user_id is not None else None,
        effective_chat=types.SimpleNamespace(type=chat_type) if chat_type is not None else None,
        effective_message=types.SimpleNamespace(reply_text=AsyncMock()),
    )

class ConfigurationTests(unittest.TestCase):
    def test_configuration_valid(self):
        bot, _ = load_bot()
        with patch.dict(os.environ, {"TELEGRAM_BOT_TOKEN": "test-token", "TELEGRAM_ALLOWED_USER_ID": str(ALLOWED_USER_ID)}):
            self.assertEqual(bot.configuration(), ("test-token", ALLOWED_USER_ID))
    def test_configuration_rejects_missing_or_invalid_values(self):
        bot, _ = load_bot()
        for token, user_id in [("", str(ALLOWED_USER_ID)), ("test-token", ""), ("test-token", "invalid"), ("test-token", "0"), ("test-token", "-1")]:
            with self.subTest(token_present=bool(token), user_id=user_id):
                with patch.dict(os.environ, {"TELEGRAM_BOT_TOKEN": token, "TELEGRAM_ALLOWED_USER_ID": user_id}):
                    with self.assertRaises(SystemExit):
                        bot.configuration()

class AuthorizationTests(unittest.TestCase):
    def setUp(self):
        self.bot, _ = load_bot()
        self.bot.ALLOWED_ID = ALLOWED_USER_ID
    def test_only_allowed_user_in_private_chat(self):
        self.assertTrue(self.bot.authorized(fake_update()))
        for update in [fake_update(user_id=123), fake_update(chat_type="group"), fake_update(user_id=None), fake_update(chat_type=None)]:
            self.assertFalse(self.bot.authorized(update))

class HandlerTests(unittest.TestCase):
    def setUp(self):
        self.bot, _ = load_bot()
        self.bot.ALLOWED_ID = ALLOWED_USER_ID
    def test_authorized_handlers_reply(self):
        for handler, expected in [(self.bot.start, "Orion Prime"), (self.bot.status, "Modelo IA: pendiente"), (self.bot.message, "He recibido")]:
            with self.subTest(handler=handler.__name__):
                update = fake_update()
                asyncio.run(handler(update, None))
                update.effective_message.reply_text.assert_awaited_once()
                self.assertIn(expected, update.effective_message.reply_text.await_args.args[0])
    def test_unauthorized_handlers_never_reply(self):
        for handler in (self.bot.start, self.bot.status, self.bot.message):
            for update in (fake_update(user_id=999), fake_update(chat_type="group")):
                asyncio.run(handler(update, None))
                update.effective_message.reply_text.assert_not_awaited()
    def test_messages_do_not_claim_canon_access(self):
        update = fake_update()
        asyncio.run(self.bot.message(update, None))
        self.assertIn("No generare respuestas fingiendo consultar el canon", update.effective_message.reply_text.await_args.args[0])

class StartupTests(unittest.TestCase):
    def test_registers_handlers_and_starts_polling(self):
        bot, ext = load_bot()
        app = ext.ApplicationBuilder.return_value.token.return_value.build.return_value
        with patch.object(bot, "configuration", return_value=("test-token", ALLOWED_USER_ID)):
            bot.main()
        ext.ApplicationBuilder.return_value.token.assert_called_once_with("test-token")
        self.assertEqual(app.add_handler.call_count, 3)
        app.run_polling.assert_called_once_with(allowed_updates=["message"], drop_pending_updates=False)
        self.assertEqual(bot.ALLOWED_ID, ALLOWED_USER_ID)

if __name__ == "__main__":
    unittest.main()
