import os
from pathlib import Path
from urllib.parse import urlsplit
from zoneinfo import ZoneInfo

from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parents[1]
load_dotenv(ROOT / ".env")

class Settings:
    def __init__(self):
        self.mode = os.getenv("APP_MODE", "production")
        if self.mode not in {"production", "development"}:
            raise RuntimeError("Unknown APP_MODE")
        self.token = os.getenv("BOT_TOKEN", "")
        self.app_url = os.getenv("APP_URL", "").strip()
        self.demo = os.getenv("APP_DEMO", "0") == "1"
        if self.demo:
            if self.mode != "development" or self.token or self.app_url:
                raise RuntimeError("Browser demo requires development without Telegram credentials or APP_URL")
            self.database = Path(os.getenv("DEMO_DATABASE_PATH", ROOT / "data/demo.sqlite3")).resolve()
            if self.database == Path(os.getenv("DATABASE_PATH", ROOT / "data/salon.sqlite3")).resolve():
                raise RuntimeError("Demo requires a separate database")
        else:
            self.database = Path(os.getenv("DATABASE_PATH", ROOT / "data/salon.sqlite3")).resolve()
        url = urlsplit(self.app_url)
        if self.app_url and (url.scheme != "https" or not url.hostname or url.username or url.password):
            raise RuntimeError("APP_URL must be a public HTTPS URL without credentials")
        self.zone = ZoneInfo(os.getenv("SALON_TIMEZONE", "Europe/Moscow"))
        self.horizon = int(os.getenv("BOOKING_HORIZON", "14"))
        if not 7 <= self.horizon <= 30:
            raise RuntimeError("BOOKING_HORIZON must be between 7 and 30")
        self.admins = {int(value) for value in os.getenv("ADMIN_IDS", "").split(",") if value.strip()}
        self.admin_chat = int(os.getenv("ADMIN_CHAT_ID") or "0")
        self.demo_admin = self.demo and os.getenv("DEMO_ADMIN") == "1"
        self.worker = self.mode == "production" and bool(self.token) and os.getenv("NOTIFICATION_WORKER", "1") == "1"
