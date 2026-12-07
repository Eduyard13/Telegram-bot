import os
import unittest
from urllib.parse import parse_qs, urlsplit
from types import SimpleNamespace
from unittest.mock import AsyncMock, patch

from aiogram import Bot
from aiogram.types import Message, Update

from bot import dp


class BotCommandTest(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.bot = Bot("100:unit-test")
        self.addAsyncCleanup(self.bot.session.close)
        self.answer = self.enterContext(patch.object(Message, "answer", new_callable=AsyncMock))
        self.enterContext(patch.object(Bot, "me", return_value=SimpleNamespace(
            username="studio_bot", active_usernames=[],
        )))
        self.enterContext(patch.dict(os.environ, {"APP_URL": "https://studio.example/?lang=ru&section=old"}))

    async def send(self, command, chat_type="private"):
        update = Update.model_validate({
            "update_id": 1,
            "message": {
                "message_id": 1, "date": 1700000000, "text": command,
                "chat": {"id": 123, "type": chat_type},
                "from": {"id": 123, "is_bot": False, "first_name": "Client"},
            },
        })
        await dp.feed_update(self.bot, update)
        args, kwargs = self.answer.await_args
        self.assertTrue(args[0].strip())
        return kwargs.get("reply_markup")

    async def test_all_client_commands_send_the_correct_web_app_button(self):
        commands = {
            "/start": "home", "/book": "booking", "/services": "services",
            "/portfolio": "portfolio", "/profile": "profile", "/help": "support",
        }
        for command, section in commands.items():
            with self.subTest(command=command):
                keyboard = await self.send(command)
                button = keyboard.inline_keyboard[0][0]
                self.assertTrue(button.text)
                url = urlsplit(button.web_app.url)
                self.assertEqual(url.hostname, "studio.example")
                self.assertEqual(parse_qs(url.query), {"lang": ["ru"], "section": [section]})

    async def test_group_button_reaches_same_section_in_private_chat(self):
        group = await self.send("/book@studio_bot", "group")
        button = group.inline_keyboard[0][0]
        self.assertIsNone(button.web_app)
        self.assertEqual(button.url, "https://t.me/studio_bot?start=book")
        private = await self.send("/start book")
        url = urlsplit(private.inline_keyboard[0][0].web_app.url)
        self.assertEqual(parse_qs(url.query)["section"], ["booking"])

    async def test_legacy_menu_and_no_app_fallback(self):
        menu = await self.send("/menu")
        self.assertEqual(menu.inline_keyboard[0][0].callback_data, "book")
        with patch.dict(os.environ, {"APP_URL": ""}):
            menu = await self.send("/start")
            self.assertEqual(menu.inline_keyboard[0][0].callback_data, "book")
            self.assertIsNone(await self.send("/help"))
            self.assertIn("/menu", self.answer.await_args.args[0])
