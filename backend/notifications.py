import asyncio
import logging
import sqlite3
from datetime import datetime, timedelta

import httpx

from .store import connection, utc_now

def claim(settings):
    now = utc_now()
    with connection(settings.database, write=True) as con:
        row = con.execute("""SELECT * FROM outbox WHERE due<=? AND
            (state='pending' OR (state='sending' AND lease_until<?)) ORDER BY due,id LIMIT 1""",
            (now.isoformat(), now.isoformat())).fetchone()
        if row is None:
            return None
        lease = (now + timedelta(seconds=90)).isoformat()
        con.execute("UPDATE outbox SET state='sending',lease_until=?,attempts=attempts+1 WHERE id=?",
                    (lease, row["id"]))
        return {**dict(row), "lease_until": lease, "attempts": row["attempts"] + 1}

def finish(settings, job, state, delay=0):
    with connection(settings.database, write=True) as con:
        con.execute("""UPDATE outbox SET state=?, due=?, lease_until=NULL
            WHERE id=? AND state='sending' AND lease_until=?""",
            (state, (utc_now() + timedelta(seconds=delay)).isoformat(), job["id"], job["lease_until"]))

async def deliver(client, settings, job):
    if job["kind"] == "reminder":
        with connection(settings.database) as con:
            row = con.execute("SELECT start,status FROM bookings WHERE id=?", (job["booking_id"],)).fetchone()
        if not row or row["status"] not in ("active", "confirmed") or (
            datetime.fromisoformat(row["start"]).replace(tzinfo=settings.zone) <= utc_now()
        ):
            finish(settings, job, "cancelled")
            return
    try:
        response = await client.post(f"https://api.telegram.org/bot{settings.token}/sendMessage",
                                     json={"chat_id": job["chat_id"], "text": job["body"]})
        data = response.json()
        if response.is_success and data.get("ok"):
            finish(settings, job, "sent")
            return
        if response.status_code in (400, 401, 403, 404):
            finish(settings, job, "failed")
            return
        retry = int(data.get("parameters", {}).get("retry_after") or 0)
    except (httpx.HTTPError, ValueError, AttributeError, TypeError):
        retry = 0
    delay = max(retry, min(3600, 15 * 2 ** min(job["attempts"], 8)))
    finish(settings, job, "failed" if job["attempts"] >= 8 else "pending", delay)

async def worker(settings):
    # Telegram embeds its credential in the URL. Keep client request logging disabled.
    logging.getLogger("httpx").setLevel(logging.WARNING)
    logging.getLogger("httpcore").setLevel(logging.WARNING)
    async with httpx.AsyncClient(timeout=15) as client:
        while True:
            try:
                job = await asyncio.to_thread(claim, settings)
                if job:
                    await deliver(client, settings, job)
                    continue
            except sqlite3.Error:
                logging.getLogger(__name__).warning("Notification queue temporarily unavailable")
            await asyncio.sleep(5)
