import sqlite3
from pathlib import Path
import os

def connect(path=None):
    path = path or os.getenv("DATABASE_PATH", "data/salon.sqlite3")
    Path(path).parent.mkdir(parents=True, exist_ok=True)
    con = sqlite3.connect(path, timeout=10)
    con.row_factory = sqlite3.Row
    con.execute("CREATE TABLE IF NOT EXISTS bookings (id INTEGER PRIMARY KEY, uid INTEGER NOT NULL, service TEXT NOT NULL, master TEXT NOT NULL, start TEXT NOT NULL, end TEXT NOT NULL, price INTEGER NOT NULL, status TEXT NOT NULL DEFAULT 'active')")
    return con

def interval_available(con, master, start, end, exclude=0):
    return not con.execute(
        "SELECT 1 FROM bookings WHERE master=? AND status IN ('active', 'confirmed') "
        "AND start<? AND end>? AND id!=?", (master, end, start, exclude)
    ).fetchone()

def available(master, start, end, exclude=0):
    with connect() as con:
        return interval_available(con, master, start, end, exclude)

def book(uid, service, master, start, end, price, old=0, validate=None, notify=None):
    with connect() as con:
        con.execute("BEGIN IMMEDIATE")
        if old and not con.execute("SELECT 1 FROM bookings WHERE id=? AND uid=? AND status IN ('active', 'confirmed')", (old,uid)).fetchone():
            return None
        if validate is not None and not validate(con):
            return None
        if not interval_available(con, master, start, end, old):
            return None
        if old:
            con.execute("UPDATE bookings SET status='cancelled' WHERE id=? AND uid=?", (old,uid))
        ident = con.execute(
            "INSERT INTO bookings(uid,service,master,start,end,price) VALUES(?,?,?,?,?,?)",
            (uid, service, master, start, end, price)
        ).lastrowid
        if notify is not None:
            notify(con, ident, old)
        return ident

def bookings(uid):
    with connect() as con:
        return [dict(r) for r in con.execute("SELECT * FROM bookings WHERE uid=? AND status IN ('active', 'confirmed') ORDER BY start",(uid,))]

def cancel(uid, ident, notify=None):
    with connect() as con:
        changed = con.execute(
            "UPDATE bookings SET status='cancelled' WHERE uid=? AND id=? AND status IN ('active', 'confirmed')",
            (uid, ident)
        ).rowcount > 0
        if changed and notify is not None:
            notify(con, ident)
        return changed
