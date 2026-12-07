import asyncio
import json
from contextlib import asynccontextmanager, suppress
from datetime import date, datetime, time, timedelta
from typing import Annotated, Literal

from fastapi import Depends, FastAPI, Header, HTTPException, Path, Request
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, ConfigDict, Field

from database import interval_available
from .auth import verified_user
from .catalog import GALLERY, GROUPS, ITEMS, PEOPLE
from .notifications import worker
from .settings import ROOT, Settings
from .store import (add_event, as_booking, check_day, connection, eligible, entries, local_now,
                    migrate, rate_limit, send_change, utc_now, valid_interval)

ACTIVE = ("active", "confirmed")
DIST = ROOT / "frontend/dist"

class Input(BaseModel):
    model_config = ConfigDict(extra="forbid")

class Reservation(Input):
    service_id: str = Field(max_length=60)
    master_id: str | None = Field(default=None, max_length=60)
    start: datetime

class Favorite(Input):
    saved: bool

class Support(Input):
    message: str = Field(min_length=3, max_length=1000)

class Status(Input):
    status: Literal["confirmed", "completed", "cancelled", "no_show"]

class ServiceSettings(Input):
    price: int = Field(ge=1, le=1_000_000)
    minutes: int = Field(ge=15, le=480)
    active: bool

class MasterSettings(Input):
    name: str = Field(min_length=1, max_length=60)
    specialty: str = Field(min_length=1, max_length=80)
    experience: int = Field(ge=0, le=80)
    active: bool
    start_hour: int = Field(ge=0, le=23)
    end_hour: int = Field(ge=1, le=24)
    weekdays: set[Annotated[int, Field(ge=0, le=6)]]

def create_app(settings=None):
    settings = settings or Settings()

    @asynccontextmanager
    async def lifespan(app):
        await asyncio.to_thread(migrate, settings.database)
        task = asyncio.create_task(worker(settings)) if settings.worker else None
        try:
            yield
        finally:
            if task:
                task.cancel()
                with suppress(asyncio.CancelledError):
                    await task

    app = FastAPI(lifespan=lifespan, docs_url=None, redoc_url=None, openapi_url=None)

    @app.middleware("http")
    async def headers(request: Request, call_next):
        response = await call_next(request)
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["Referrer-Policy"] = "no-referrer"
        if request.url.path.startswith("/api/"):
            response.headers["Cache-Control"] = "no-store"
        return response

    def user(init_data: Annotated[str | None, Header(alias="X-Telegram-Init-Data")] = None,
             browser_demo: Annotated[str | None, Header(alias="X-Lumiere-Demo")] = None):
        identity = verified_user(init_data, settings.token)
        if settings.demo and browser_demo == "1" and not init_data:
            return {"id": 900001, "name": "Елена", "photo": "", "admin": settings.demo_admin}
        if not identity:
            raise HTTPException(401, "Откройте приложение через Telegram")
        return {**identity, "admin": identity["id"] in settings.admins}

    def admin(identity=Depends(user)):
        if not identity["admin"]:
            raise HTTPException(403, "Доступно администраторам")
        return identity

    @app.get("/api/health")
    def health():
        with connection(settings.database) as con:
            con.execute("SELECT id FROM bookings LIMIT 1").fetchone()
        return {"status": "ok"}

    @app.get("/api/catalog")
    def catalog():
        with connection(settings.database) as con:
            return {"groups": GROUPS, "services": [x for x in entries(con, "service").values() if x["active"]],
                    "masters": [x for x in entries(con, "master").values() if x["active"]],
                    "gallery": GALLERY, "today": local_now(settings).date(), "now": local_now(settings).isoformat(),
                    "horizon": settings.horizon,
                    "timezone": str(settings.zone), "demo": settings.demo}

    @app.get("/api/slots")
    def slots(service_id: str, day: date, master_id: str | None = None,
              booking_id: int = 0, init_data: Annotated[str | None, Header(alias="X-Telegram-Init-Data")] = None,
              browser_demo: Annotated[str | None, Header(alias="X-Lumiere-Demo")] = None):
        now = local_now(settings)
        check_day(day, now, settings)
        with connection(settings.database) as con:
            old = None
            if booking_id:
                identity = user(init_data, browser_demo)
                old = owned(con, booking_id, identity["id"], now)
                if as_booking(old)["service_id"] != service_id:
                    raise HTTPException(422, "Для переноса сохраните исходную услугу")
            service, masters = eligible(con, service_id, master_id, day)
            duration = (datetime.fromisoformat(old["end"]) - datetime.fromisoformat(old["start"])
                        if old else timedelta(minutes=service["minutes"]))
            midnight = datetime.combine(day, time.min)
            times = []
            for offset in range(0, 1440, 30):
                start = midnight + timedelta(minutes=offset)
                end = start + duration
                if any(valid_interval(start, end, master, now) and interval_available(
                    con, master["legacy"], start.isoformat(), end.isoformat(), booking_id
                ) for master in masters):
                    times.append(start.isoformat(timespec="minutes"))
            return times

    @app.get("/api/me")
    def me(identity=Depends(user)):
        with connection(settings.database) as con:
            completed = con.execute("SELECT count(*) FROM bookings WHERE uid=? AND status='completed'",
                                    (identity["id"],)).fetchone()[0]
            saved = [r[0] for r in con.execute("SELECT service_id FROM favorites WHERE uid=?", (identity["id"],))]
            services = entries(con, "service")
            offers = [ident for ident in dict.fromkeys([*saved, "hair-care", "toning"]) if
                      ident in services and services[ident]["active"]][:4]
        return {**identity, "favorites": saved, "offers": offers, "visits": completed,
                "tier": "Ателье" if completed >= 3 else "Гость"}

    @app.get("/api/bookings")
    def bookings(identity=Depends(user)):
        with connection(settings.database) as con:
            rows = con.execute("SELECT * FROM bookings WHERE uid=? ORDER BY start DESC,id DESC", (identity["id"],))
            return [as_booking(row) for row in rows]

    @app.put("/api/favorites/{service_id}")
    def favorite(service_id: str, body: Favorite, identity=Depends(user)):
        if service_id not in ITEMS:
            raise HTTPException(404, "Услуга не найдена")
        with connection(settings.database, write=True) as con:
            rate_limit(con, identity["id"])
            if body.saved:
                con.execute("INSERT OR IGNORE INTO favorites VALUES (?,?)", (identity["id"], service_id))
            else:
                con.execute("DELETE FROM favorites WHERE uid=? AND service_id=?", (identity["id"], service_id))
        return body

    @app.post("/api/support", status_code=201)
    def support(body: Support, identity=Depends(user)):
        message = body.message.strip()
        if len(message) < 3:
            raise HTTPException(422, "Введите сообщение")
        with connection(settings.database, write=True) as con:
            rate_limit(con, identity["id"])
            ident = con.execute("INSERT INTO support(uid,message,created_at) VALUES (?,?,?)",
                                (identity["id"], message, utc_now().isoformat())).lastrowid
            if settings.admin_chat:
                add_event(con, f"support:{ident}", "support", settings.admin_chat,
                          f"Обращение №{ident} · Telegram ID {identity['id']}\n{message}")
        return {"id": ident}

    def limit_mutation(uid, key):
        with connection(settings.database, write=True) as con:
            if not con.execute("SELECT 1 FROM requests WHERE uid=? AND key=?", (uid, key)).fetchone():
                rate_limit(con, uid)

    def change(uid, key, action, ident=0, body=None):
        limit_mutation(uid, key)
        payload = json.dumps([action, ident, body.model_dump(mode="json") if body else None], sort_keys=True)
        with connection(settings.database, write=True) as con:
            existing = con.execute("SELECT payload,result FROM requests WHERE uid=? AND key=?", (uid, key)).fetchone()
            if existing:
                if existing["payload"] != payload:
                    raise HTTPException(409, "Ключ запроса уже использован для другого действия")
                return json.loads(existing["result"])
            now = local_now(settings)
            old = owned(con, ident, uid, now) if ident else None
            if action == "cancelled":
                con.execute("UPDATE bookings SET status='cancelled', revision=revision+1 WHERE id=?", (ident,))
            else:
                if body.start.tzinfo is not None:
                    raise HTTPException(422, "Укажите местное время салона")
                check_day(body.start.date(), now, settings)
                if old and as_booking(old)["service_id"] != body.service_id:
                    raise HTTPException(422, "Для переноса сохраните исходную услугу")
                service, masters = eligible(con, body.service_id, body.master_id, body.start.date())
                duration = (datetime.fromisoformat(old["end"]) - datetime.fromisoformat(old["start"])
                            if old else timedelta(minutes=service["minutes"]))
                end = body.start + duration
                valid = [item for item in masters if valid_interval(body.start, end, item, now)]
                if not valid:
                    raise HTTPException(422, "Время вне рабочего графика")
                start_iso, end_iso = body.start.isoformat(), end.isoformat()
                chosen = next((item for item in valid if interval_available(
                    con, item["legacy"], start_iso, end_iso, ident)), None)
                if not chosen:
                    raise HTTPException(409, "Это время уже занято. Выберите другое.")
                if old:
                    con.execute("""UPDATE bookings SET master=?,master_id=?,master_name=?,start=?,end=?,
                        revision=revision+1 WHERE id=?""",
                        (chosen["legacy"], chosen["id"], chosen["name"], start_iso, end_iso, ident))
                else:
                    ident = con.execute("""INSERT INTO bookings(uid,service,master,start,end,price,
                        service_id,master_id,master_name) VALUES (?,?,?,?,?,?,?,?,?)""",
                        (uid, service["name"], chosen["legacy"], start_iso, end_iso, service["price"],
                         service["id"], chosen["id"], chosen["name"])).lastrowid
            result = as_booking(con.execute("SELECT * FROM bookings WHERE id=?", (ident,)).fetchone())
            send_change(con, settings, result, action)
            con.execute("INSERT INTO requests VALUES (?,?,?,?)", (uid, key, payload, json.dumps(result)))
            return result

    Key = Annotated[str, Header(alias="Idempotency-Key", min_length=8, max_length=100)]
    BookingId = Annotated[int, Path(gt=0)]

    @app.post("/api/bookings", status_code=201)
    def create(body: Reservation, key: Key, identity=Depends(user)):
        return change(identity["id"], key, "created", body=body)

    @app.post("/api/bookings/{ident}/cancel")
    def cancel(ident: BookingId, key: Key, identity=Depends(user)):
        return change(identity["id"], key, "cancelled", ident)

    @app.post("/api/bookings/{ident}/reschedule")
    def move(ident: BookingId, body: Reservation, key: Key, identity=Depends(user)):
        return change(identity["id"], key, "moved", ident, body)

    @app.get("/api/admin")
    def calendar(day: date, master_id: str | None = None, status: str | None = None, identity=Depends(admin)):
        if day == date.max:
            raise HTTPException(422, "Выберите другую дату")
        with connection(settings.database) as con:
            rows = [as_booking(row) for row in con.execute(
                "SELECT * FROM bookings WHERE start>=? AND start<? ORDER BY start,id",
                (day.isoformat(), (day + timedelta(days=1)).isoformat()))]
            utilization = {}
            masters = entries(con, "master")
            for ident, master in masters.items():
                capacity = (master["end_hour"] - master["start_hour"]) * 60 if (
                    master["active"] and day.weekday() in master["weekdays"]
                ) else 0
                booked = sum(int((datetime.fromisoformat(row["end"]) -
                                  datetime.fromisoformat(row["start"])).total_seconds() / 60)
                             for row in rows if row["master_id"] == ident and row["status"] in ACTIVE)
                utilization[ident] = {"booked": booked, "capacity": capacity}
            return {"utilization": utilization, "bookings": [row for row in rows if (not master_id or row["master_id"] == master_id)
                    and (not status or row["status"] == status)],
                    "services": list(entries(con, "service").values()),
                    "masters": list(masters.values()),
                    "support": [dict(row) for row in con.execute("SELECT * FROM support ORDER BY id DESC LIMIT 50")]}

    @app.patch("/api/admin/bookings/{ident}")
    def status(ident: int, body: Status, identity=Depends(admin)):
        with connection(settings.database, write=True) as con:
            rate_limit(con, identity["id"])
            row = con.execute("SELECT * FROM bookings WHERE id=?", (ident,)).fetchone()
            if not row:
                raise HTTPException(404, "Запись не найдена")
            if row["status"] == body.status:
                return as_booking(row)
            if row["status"] not in ACTIVE:
                raise HTTPException(409, "Статус завершённой записи изменить нельзя")
            future = datetime.fromisoformat(row["start"]) > local_now(settings)
            if future and body.status in ("completed", "no_show"):
                raise HTTPException(422, "Визит ещё не начался")
            con.execute("UPDATE bookings SET status=?,revision=revision+1 WHERE id=?", (body.status, ident))
            result = as_booking(con.execute("SELECT * FROM bookings WHERE id=?", (ident,)).fetchone())
            send_change(con, settings, result, body.status)
            return result

    def save_setting(identity, kind, ident, body):
        with connection(settings.database, write=True) as con:
            rate_limit(con, identity["id"])
            con.execute("""INSERT INTO settings VALUES (?,?,?) ON CONFLICT(kind,id)
                           DO UPDATE SET body=excluded.body""", (kind, ident, body.model_dump_json()))
            return entries(con, kind)[ident]

    @app.put("/api/admin/services/{ident}")
    def update_service(ident: str, body: ServiceSettings, identity=Depends(admin)):
        if ident not in ITEMS:
            raise HTTPException(404, "Услуга не найдена")
        return save_setting(identity, "service", ident, body)

    @app.put("/api/admin/masters/{ident}")
    def update_master(ident: str, body: MasterSettings, identity=Depends(admin)):
        if ident not in PEOPLE:
            raise HTTPException(404, "Мастер не найден")
        if body.start_hour >= body.end_hour or not body.name.strip() or not body.specialty.strip():
            raise HTTPException(422, "Проверьте имя и часы работы")
        return save_setting(identity, "master", ident, body)

    if DIST.is_dir():
        app.mount("/assets", StaticFiles(directory=DIST / "assets"), name="assets")

        @app.get("/")
        def index():
            return FileResponse(DIST / "index.html", headers={"Cache-Control": "no-cache"})

    return app

def owned(con, ident, uid, now):
    row = con.execute("SELECT * FROM bookings WHERE id=? AND uid=?", (ident, uid)).fetchone()
    if not row:
        raise HTTPException(404, "Запись не найдена")
    if row["status"] not in ACTIVE or datetime.fromisoformat(row["start"]) <= now:
        raise HTTPException(409, "Эту запись уже нельзя изменить")
    return row

app = create_app()
