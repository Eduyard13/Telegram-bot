from catalog import SERVICES
from .catalog import LEGACY_MASTERS
from .settings import Settings
from .store import as_booking, connection, entries, local_now, send_change, valid_interval

def offerings():
    with connection(Settings().database) as con:
        data = entries(con, "service")
    return {
        group: [
            (f"classic-{group}-{index + 1}", (name, item["price"], item["minutes"]))
            for index, (name, _, _) in enumerate(services)
            if (item := data[f"classic-{group}-{index + 1}"])["active"]
        ]
        for group, (_, services) in SERVICES.items()
    }

def permits(con, master, start, end, service_id=None, quoted_price=None):
    person = entries(con, "master").get(LEGACY_MASTERS.get(master))
    if not person or not person["active"] or start.weekday() not in person["weekdays"]:
        return False
    if service_id is not None:
        service = entries(con, "service").get(service_id)
        if not service or not service["active"] or person["id"] not in service["master_ids"]:
            return False
        if quoted_price is not None and (service["price"] != quoted_price or
                                        (end - start).total_seconds() != 60 * service["minutes"]):
            return False
    return valid_interval(start, end, person, local_now(Settings()))

def slot_available(master, start, end, service_id=None):
    with connection(Settings().database) as con:
        return permits(con, master, start, end, service_id)

def notify(con, ident, old=0, service_id=None):
    settings = Settings()
    if old:
        original = con.execute("SELECT service_id FROM bookings WHERE id=?", (old,)).fetchone()
        service_id = original["service_id"] or service_id
        con.execute("""UPDATE outbox SET state='cancelled' WHERE booking_id=? AND kind='reminder'
                       AND state IN ('pending','sending')""", (old,))
    row = con.execute("SELECT * FROM bookings WHERE id=?", (ident,)).fetchone()
    if row["status"] == "cancelled":
        con.execute("UPDATE bookings SET revision=revision+1 WHERE id=?", (ident,))
        action = "cancelled"
    else:
        con.execute("UPDATE bookings SET service_id=?,master_id=?,previous_booking_id=? WHERE id=?",
                    (service_id or as_booking(row)["service_id"], LEGACY_MASTERS.get(row["master"]), old or None, ident))
        action = "moved" if old else "created"
    result = as_booking(con.execute("SELECT * FROM bookings WHERE id=?", (ident,)).fetchone())
    send_change(con, settings, result, action)
