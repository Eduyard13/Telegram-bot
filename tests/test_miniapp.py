import asyncio
import hashlib
import hmac
import json
import os
import tempfile
import time
import unittest
from concurrent.futures import ThreadPoolExecutor
from datetime import date, timedelta
from pathlib import Path
from unittest.mock import AsyncMock, patch
from types import SimpleNamespace
from urllib.parse import urlencode

import httpx
from fastapi.testclient import TestClient

import database
import bot
from backend.auth import verified_user
from backend.main import create_app
from backend.notifications import claim, deliver
from backend.settings import Settings
from backend.store import connection

TOKEN = "fixture-token"

def signed(uid=10, age=0):
    fields = {"auth_date": str(int(time.time()) - age), "query_id": "test",
              "user": json.dumps({"id": uid, "first_name": "Елена"}, ensure_ascii=False)}
    check = "\n".join(f"{key}={value}" for key, value in sorted(fields.items()))
    key = hmac.digest(b"WebAppData", TOKEN.encode(), hashlib.sha256)
    return urlencode({**fields, "hash": hmac.new(key, check.encode(), hashlib.sha256).hexdigest()})

class MiniAppTest(unittest.TestCase):
    def setUp(self):
        stack = tempfile.TemporaryDirectory()
        self.addCleanup(stack.cleanup)
        self.path = Path(stack.name) / "salon.sqlite3"
        self.addCleanup(patch.stopall)
        patch.dict(os.environ, {"APP_MODE": "production", "APP_DEMO": "0", "BOT_TOKEN": TOKEN,
                                "ADMIN_IDS": "99", "ADMIN_CHAT_ID": "98", "NOTIFICATION_WORKER": "0",
                                "DATABASE_PATH": str(self.path), "BOOKING_HORIZON": "14"}).start()
        self.settings = Settings()
        self.client = self.enterContext(TestClient(create_app(self.settings)))
        self.today = self.client.get("/api/catalog").json()["today"]
        self.day = str((date.fromisoformat(self.today) + timedelta(days=2)))

    def headers(self, uid=10, key="test-request-001"):
        return {"X-Telegram-Init-Data": signed(uid), "Idempotency-Key": key}

    def booking(self, uid=10, key="test-request-001", start="10:00", master="hair-1", service="women-cut"):
        return self.client.post("/api/bookings", headers=self.headers(uid, key),
                                json={"service_id": service, "master_id": master, "start": self.day + "T" + start})

    def test_signed_expired_invalid_and_no_bypass(self):
        self.assertEqual(verified_user(signed(), TOKEN)["name"], "Елена")
        self.assertIsNone(verified_user(signed(age=86405), TOKEN))
        self.assertIsNone(verified_user(signed(age=-60), TOKEN))
        self.assertIsNone(verified_user(signed() + "&hash=duplicate", TOKEN))
        self.assertIsNone(verified_user(signed().replace("10%2C", "99%2C"), TOKEN))
        self.assertEqual(self.client.get("/api/me", headers={"X-Lumiere-Demo": "1"}).status_code, 401)
        self.assertEqual(self.client.get("/api/bookings").status_code, 401)
        with patch.dict(os.environ, {"APP_DEMO": "1"}), self.assertRaises(RuntimeError):
            Settings()

    def test_migration_and_shared_overlap(self):
        with patch.dict(os.environ, {"DATABASE_PATH": str(self.path)}):
            legacy = database.book(10, "Стрижка и укладка", "Анна — стилист",
                                   self.day + "T10:00:00", self.day + "T11:00:00", 2500)
            self.assertEqual(self.booking(uid=11).status_code, 409)
            book = self.booking(uid=11, start="11:00").json()
            self.assertFalse(database.available("Анна — стилист", self.day + "T11:30:00", self.day + "T12:30:00"))
        with TestClient(create_app(self.settings)) as new:
            rows = new.get("/api/bookings", headers=self.headers()).json()
            self.assertEqual((rows[0]["id"], rows[0]["service_id"]), (legacy, "classic-hair-1"))
            self.assertEqual(new.get("/api/bookings", headers=self.headers(11)).json()[0]["id"], book["id"])

    def test_ownership_conflicts_move_cancel_and_replay(self):
        first = self.booking().json()
        self.assertEqual(first["price"], 3500)
        self.assertEqual(self.booking().json(), first)
        self.assertEqual(self.booking(start="12:00").status_code, 409)
        other = self.booking(uid=11, start="12:00")
        self.assertEqual(other.status_code, 201)
        move = f"/api/bookings/{first['id']}/reschedule"
        payload = {"service_id": "women-cut", "master_id": "hair-1", "start": self.day + "T12:30"}
        self.assertEqual(self.client.post(move, headers=self.headers(11, "steal-booking"), json=payload).status_code, 404)
        self.assertEqual(self.client.post(move, headers=self.headers(10, "own-booking"), json=payload).status_code, 409)
        self.assertEqual(self.client.get("/api/bookings", headers=self.headers()).json(), [first])
        payload["start"] = self.day + "T14:00"
        result = self.client.post(move, headers=self.headers(10, "move-booking"), json=payload).json()
        self.assertEqual((result["id"], result["start"]), (first["id"], self.day + "T14:00:00"))
        cancel = f"/api/bookings/{first['id']}/cancel"
        self.assertEqual(self.client.post(cancel, headers=self.headers(11, "cancel-other")).status_code, 404)
        cancelled = self.client.post(cancel, headers=self.headers(10, "cancel-mine")).json()
        self.assertEqual(cancelled["status"], "cancelled")
        self.assertEqual(self.client.post(cancel, headers=self.headers(10, "cancel-mine")).json(), cancelled)
        self.assertEqual(self.booking(uid=12, start="14:00").status_code, 201)
        with connection(self.path) as con:
            self.assertEqual(con.execute("SELECT count(*) FROM outbox WHERE kind='cancelled'").fetchone()[0], 2)
            self.assertFalse(con.execute("SELECT 1 FROM outbox WHERE booking_id=? AND kind='reminder' AND state='pending'",
                                         (first["id"],)).fetchone())

    def test_concurrent_bookings_and_any_master(self):
        with ThreadPoolExecutor(max_workers=2) as pool:
            outcomes = list(pool.map(self.booking, (10, 11)))
        self.assertEqual(sorted(result.status_code for result in outcomes), [201, 409])
        result = self.booking(12, master=None)
        self.assertEqual(result.status_code, 201)
        self.assertEqual(result.json()["master_id"], "hair-2")
        with ThreadPoolExecutor(max_workers=2) as pool:
            outcomes = list(pool.map(lambda _: self.booking(13, start="13:00"), range(2)))
        self.assertEqual(outcomes[0].json(), outcomes[1].json())

    def test_api_validation_and_slots(self):
        self.assertEqual(self.booking(service="nails").status_code, 422)
        self.assertEqual(self.booking(master="brows-1").status_code, 422)
        self.assertEqual(self.booking(start="10:15").status_code, 422)
        self.assertEqual(self.booking(start="19:30").status_code, 422)
        self.assertEqual(self.booking(start="10:00+03:00").status_code, 422)
        self.assertEqual(self.client.post("/api/bookings/0/cancel", headers=self.headers()).status_code, 422)
        tampered = {"service_id": "women-cut", "start": self.day + "T10:00", "price": 1}
        self.assertEqual(self.client.post("/api/bookings", json=tampered, headers=self.headers()).status_code, 422)
        self.assertEqual(self.client.get("/api/slots", params={"service_id": "women-cut", "day": "2000-01-01"}).status_code, 422)
        endpoint = "/api/slots"
        params = {"service_id": "women-cut", "master_id": "hair-1", "day": self.day}
        self.assertIn(self.day + "T10:00", self.client.get(endpoint, params=params).json())
        self.booking()
        self.assertNotIn(self.day + "T10:00", self.client.get(endpoint, params=params).json())

    def test_admin_favorites_offers_and_support(self):
        self.assertEqual(self.client.get("/api/admin", params={"day": self.day}, headers=self.headers()).status_code, 403)
        book = self.booking().json()
        admin = self.headers(99)
        patch_url = f"/api/admin/bookings/{book['id']}"
        self.assertEqual(self.client.patch(patch_url, json={"status": "confirmed"}, headers=admin).json()["status"], "confirmed")
        self.assertEqual(self.client.patch(patch_url, json={"status": "completed"}, headers=admin).status_code, 422)
        rows = self.client.get("/api/admin", params={"day": self.day, "status": "confirmed"}, headers=admin).json()
        self.assertEqual(len(rows["bookings"]), 1)
        update = self.client.put("/api/admin/services/women-cut", headers=admin,
                                 json={"price": 3700, "minutes": 75, "active": True})
        self.assertEqual(update.json()["price"], 3700)
        self.assertEqual(self.booking(uid=12, start="12:00").json()["price"], 3700)
        person = {"name": "Анна", "specialty": "стилист", "experience": 7, "active": True,
                  "start_hour": 12, "end_hour": 20, "weekdays": list(range(7))}
        self.assertEqual(self.client.put("/api/admin/masters/hair-1", json=person, headers=admin).status_code, 200)
        self.assertEqual(self.booking(uid=13, start="11:00").status_code, 422)
        self.client.put("/api/favorites/women-cut", headers=self.headers(), json={"saved": True})
        user = self.client.get("/api/me", headers=self.headers()).json()
        self.assertIn("women-cut", user["favorites"])
        self.assertIn("women-cut", user["offers"])
        self.assertEqual(self.client.get("/api/me", headers=self.headers(11)).json()["favorites"], [])
        self.assertEqual(self.client.post("/api/support", headers=self.headers(),
                                          json={"message": "Вопрос о визите"}).status_code, 201)

    def test_rate_limit(self):
        for _ in range(15):
            self.assertEqual(self.client.put("/api/favorites/women-cut", headers=self.headers(),
                                             json={"saved": True}).status_code, 200)
        self.assertEqual(self.booking().status_code, 429)

    def test_rejected_mutations_count_towards_limit(self):
        for index in range(15):
            self.assertEqual(self.booking(start="10:15", key=f"invalid-request-{index:02}").status_code, 422)
        self.assertEqual(self.booking().status_code, 429)

    def test_bot_entry_and_legacy_events_share_the_database(self):
        message = SimpleNamespace(text="/start", chat=SimpleNamespace(type="private"), answer=AsyncMock())
        state = SimpleNamespace(clear=AsyncMock())
        with patch.dict(os.environ, {"APP_URL": "https://lumiere.example"}):
            asyncio.run(bot.start(message, state))
            keyboard = message.answer.await_args.kwargs["reply_markup"]
            self.assertEqual(keyboard.inline_keyboard[0][0].web_app.url, "https://lumiere.example")
            message.text = "/menu"
            asyncio.run(bot.start(message, state))
            self.assertEqual(message.answer.await_args.kwargs["reply_markup"].inline_keyboard[0][0].callback_data, "book")
            ident = database.book(10, "Стрижка и укладка", "Анна — стилист",
                                  self.day + "T10:00:00", self.day + "T11:00:00", 2500,
                                  notify=bot.classic.notify)
            self.assertEqual(self.client.get("/api/bookings", headers=self.headers()).json()[0]["id"], ident)
            self.assertTrue(database.cancel(10, ident, notify=bot.classic.notify))
        with connection(self.path) as con:
            self.assertEqual(con.execute("SELECT COUNT(*) FROM outbox WHERE kind='created'").fetchone()[0], 2)
            reminder = con.execute("SELECT state FROM outbox WHERE kind='reminder'").fetchone()
            self.assertEqual(reminder["state"], "cancelled")

    def test_outbox_retry_without_rollback(self):
        self.assertEqual(self.booking().status_code, 201)
        first = claim(self.settings)
        self.assertEqual(first["kind"], "created")
        self.assertEqual({first["chat_id"], claim(self.settings)["chat_id"]}, {10, 98})
        self.assertIsNone(claim(self.settings))
        async def verify():
            async with httpx.AsyncClient(transport=httpx.MockTransport(
                lambda _: httpx.Response(503, json={"ok": False})
            )) as client:
                await deliver(client, self.settings, first)
            with connection(self.path, write=True) as con:
                row = con.execute("SELECT state,attempts FROM outbox WHERE id=?", (first["id"],)).fetchone()
                self.assertEqual(tuple(row), ("pending", 1))
                con.execute("UPDATE outbox SET due='2000-01-01T00:00:00+00:00' WHERE id=?", (first["id"],))
            retry = claim(self.settings)
            self.assertEqual(retry["id"], first["id"])
            async with httpx.AsyncClient(transport=httpx.MockTransport(
                lambda _: httpx.Response(200, json={"ok": True})
            )) as client:
                await deliver(client, self.settings, retry)
            self.assertIsNone(claim(self.settings))
        asyncio.run(verify())
        self.assertEqual(len(self.client.get("/api/bookings", headers=self.headers()).json()), 1)
