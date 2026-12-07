import json
from contextlib import contextmanager
from datetime import datetime, time, timedelta, timezone

from fastapi import HTTPException

from database import connect, interval_available
from .catalog import ITEMS, PEOPLE, LEGACY_SERVICES, LEGACY_MASTERS

SCHEMA = """
CREATE TABLE IF NOT EXISTS settings (kind TEXT, id TEXT, body TEXT NOT NULL, PRIMARY KEY(kind,id));
CREATE TABLE IF NOT EXISTS favorites (uid INTEGER, service_id TEXT, PRIMARY KEY(uid,service_id));
CREATE TABLE IF NOT EXISTS requests (
  uid INTEGER, key TEXT, payload TEXT NOT NULL, result TEXT NOT NULL, PRIMARY KEY(uid,key)
);
CREATE TABLE IF NOT EXISTS activity (uid INTEGER NOT NULL, at INTEGER NOT NULL);
CREATE INDEX IF NOT EXISTS activity_at ON activity(at);
CREATE TABLE IF NOT EXISTS support (id INTEGER PRIMARY KEY, uid INTEGER NOT NULL, message TEXT NOT NULL,
  created_at TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS outbox (
  id INTEGER PRIMARY KEY, event_key TEXT NOT NULL UNIQUE, booking_id INTEGER, kind TEXT NOT NULL,
  chat_id INTEGER NOT NULL, body TEXT NOT NULL, due TEXT NOT NULL, state TEXT NOT NULL DEFAULT 'pending',
  attempts INTEGER NOT NULL DEFAULT 0, lease_until TEXT
);
CREATE INDEX IF NOT EXISTS outbox_due ON outbox(state,due);
"""

@contextmanager
def connection(path, write=False):
    con = connect(path)
    try:
        with con:
            if write:
                con.execute("BEGIN IMMEDIATE")
            yield con
    finally:
        con.close()

def migrate(path):
    with connection(path) as con:
        con.execute("PRAGMA journal_mode=WAL")
        con.executescript(SCHEMA)
    with connection(path, write=True) as con:
        existing = {row["name"] for row in con.execute("PRAGMA table_info(bookings)")}
        for name, kind in {"service_id": "TEXT", "master_id": "TEXT", "master_name": "TEXT",
                           "revision": "INTEGER NOT NULL DEFAULT 0", "previous_booking_id": "INTEGER"}.items():
            if name not in existing:
                con.execute(f"ALTER TABLE bookings ADD COLUMN {name} {kind}")
        con.execute("CREATE INDEX IF NOT EXISTS bookings_master_start ON bookings(master,start)")
        con.execute("CREATE INDEX IF NOT EXISTS bookings_uid_start ON bookings(uid,start)")
        for (name, price, minutes), ident in LEGACY_SERVICES.items():
            con.execute("""UPDATE bookings SET service_id=? WHERE service_id IS NULL AND service=?
                           AND price=? AND round((julianday(end)-julianday(start))*1440)=?""",
                        (ident, name, price, minutes))
        for legacy, ident in LEGACY_MASTERS.items():
            con.execute("UPDATE bookings SET master_id=? WHERE master_id IS NULL AND master=?", (ident, legacy))

def entries(con, kind):
    original = ITEMS if kind == "service" else PEOPLE
    overrides = {row["id"]: json.loads(row["body"]) for row in con.execute(
        "SELECT id,body FROM settings WHERE kind=?", (kind,))}
    return {ident: {**item, **overrides.get(ident, {})} for ident, item in original.items()}

def local_now(settings):
    return datetime.now(settings.zone).replace(tzinfo=None)

def as_booking(row):
    result = dict(row)
    result["service_id"] = result["service_id"] or LEGACY_SERVICES.get((
        result["service"], result["price"],
        int((datetime.fromisoformat(result["end"]) - datetime.fromisoformat(result["start"])).total_seconds() / 60),
    ))
    result["master_id"] = result["master_id"] or LEGACY_MASTERS.get(result["master"])
    result["master"] = result.pop("master_name") or result["master"].split(" — ")[0]
    return result

def eligible(con, service_id, master_id, day):
    service = entries(con, "service").get(service_id)
    if not service or not service["active"]:
        raise HTTPException(422, "Услуга недоступна")
    people = entries(con, "master")
    if master_id and master_id not in service["master_ids"]:
        raise HTTPException(422, "Мастер не оказывает эту услугу")
    selected = (master_id,) if master_id else service["master_ids"]
    return service, [people[ident] for ident in selected
                     if people[ident]["active"] and day.weekday() in people[ident]["weekdays"]]

def check_day(day, now, settings):
    if not now.date() <= day < now.date() + timedelta(days=settings.horizon):
        raise HTTPException(422, "Дата вне доступного периода")

def valid_interval(start, end, master, now):
    return (start > now and start.minute in (0, 30) and start.second == start.microsecond == 0
            and start.hour >= master["start_hour"]
            and end <= datetime.combine(start.date(), time.min) + timedelta(hours=master["end_hour"]))

def utc_now():
    return datetime.now(timezone.utc)

def add_event(con, key, kind, chat_id, body, due=None, booking_id=None):
    con.execute("""INSERT OR IGNORE INTO outbox(event_key,booking_id,kind,chat_id,body,due)
                   VALUES (?,?,?,?,?,?)""", (key, booking_id, kind, chat_id, body, (due or utc_now()).isoformat()))

def send_change(con, settings, booking, kind):
    ident, revision = booking["id"], booking["revision"]
    title = {"created": "Запись подтверждена", "moved": "Запись перенесена",
             "cancelled": "Запись отменена", "confirmed": "Визит подтверждён",
             "completed": "Визит завершён", "no_show": "Визит отмечен как пропущенный"}[kind]
    start = datetime.fromisoformat(booking["start"])
    body = f"{title} · №{ident}\n{booking['service']}\n{booking['master']} · {start:%d.%m.%Y %H:%M}"
    if kind not in ("created", "confirmed"):
        con.execute("""UPDATE outbox SET state='cancelled' WHERE booking_id=? AND kind='reminder'
                       AND state IN ('pending','sending')""", (ident,))
    add_event(con, f"{ident}:{revision}:{kind}:client", kind, booking["uid"], body, booking_id=ident)
    if settings.admin_chat and settings.admin_chat != booking["uid"]:
        add_event(con, f"{ident}:{revision}:{kind}:admin", kind, settings.admin_chat, body, booking_id=ident)
    if kind in ("created", "moved"):
        reminder = start.replace(tzinfo=settings.zone).astimezone(timezone.utc) - timedelta(hours=2)
        if reminder > utc_now():
            add_event(con, f"{ident}:{revision}:reminder", "reminder", booking["uid"],
                      f"Напоминание о визите · №{ident}\n{booking['service']}\n"
                      f"{booking['master']} · {start:%d.%m.%Y %H:%M}", reminder, ident)

def rate_limit(con, uid):
    stamp = int(utc_now().timestamp())
    con.execute("DELETE FROM activity WHERE at < ?", (stamp - 60,))
    if con.execute("SELECT count(*) FROM activity WHERE uid=?", (uid,)).fetchone()[0] >= 15:
        raise HTTPException(429, "Слишком много действий. Повторите через минуту.")
    con.execute("INSERT INTO activity VALUES (?,?)", (uid, stamp))
