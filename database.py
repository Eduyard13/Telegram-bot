import sqlite3
from pathlib import Path
import os

def connect():
    path = os.getenv("DATABASE_PATH", "data/salon.sqlite3")
    Path(path).parent.mkdir(parents=True, exist_ok=True)
    con = sqlite3.connect(path, timeout=10)
    con.row_factory = sqlite3.Row
    con.execute("CREATE TABLE IF NOT EXISTS bookings (id INTEGER PRIMARY KEY, uid INTEGER NOT NULL, service TEXT NOT NULL, master TEXT NOT NULL, start TEXT NOT NULL, end TEXT NOT NULL, price INTEGER NOT NULL, status TEXT NOT NULL DEFAULT 'active')")
    return con

def available(master, start, end, exclude=0):
    with connect() as con:
        return not con.execute("SELECT 1 FROM bookings WHERE master=? AND status='active' AND start<? AND end>? AND id!=?", (master,end,start,exclude)).fetchone()

def book(uid, service, master, start, end, price, old=0):
    with connect() as con:
        con.execute("BEGIN IMMEDIATE")
        if old and not con.execute("SELECT 1 FROM bookings WHERE id=? AND uid=? AND status='active'", (old,uid)).fetchone():
            return None
        if con.execute("SELECT 1 FROM bookings WHERE master=? AND status='active' AND start<? AND end>? AND id!=?", (master,end,start,old)).fetchone():
            return None
        if old:
            con.execute("UPDATE bookings SET status='cancelled' WHERE id=? AND uid=?", (old,uid))
        return con.execute("INSERT INTO bookings(uid,service,master,start,end,price) VALUES(?,?,?,?,?,?)",(uid,service,master,start,end,price)).lastrowid

def bookings(uid):
    with connect() as con:
        return [dict(r) for r in con.execute("SELECT * FROM bookings WHERE uid=? AND status='active' ORDER BY start",(uid,))]

def cancel(uid, ident):
    with connect() as con:
        return con.execute("UPDATE bookings SET status='cancelled' WHERE uid=? AND id=? AND status='active'",(uid,ident)).rowcount > 0
