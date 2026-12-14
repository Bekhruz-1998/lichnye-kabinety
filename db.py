"""Доступ к базе данных SQLite."""
import sqlite3
from datetime import datetime

from flask import current_app, g

FMT = "%Y-%m-%d %H:%M:%S"


def now() -> str:
    return datetime.now().strftime(FMT)


def connect(path) -> sqlite3.Connection:
    con = sqlite3.connect(path, timeout=10)
    con.row_factory = sqlite3.Row
    con.execute("PRAGMA foreign_keys = ON")
    # встроенная LOWER в SQLite не умеет кириллицу
    con.create_function("ULOWER", 1, lambda s: (s or "").lower())
    return con


def get_db() -> sqlite3.Connection:
    if "db" not in g:
        g.db = connect(current_app.config["DB_PATH"])
    return g.db


def close_db(_error=None):
    con = g.pop("db", None)
    if con is not None:
        con.close()


def rows(sql, *args):
    return get_db().execute(sql, args).fetchall()


def row(sql, *args):
    return get_db().execute(sql, args).fetchone()


def value(sql, *args):
    found = get_db().execute(sql, args).fetchone()
    return found[0] if found else None


def run(sql, *args) -> int:
    """Выполняет запрос на изменение и возвращает id новой записи."""
    con = get_db()
    cur = con.execute(sql, args)
    con.commit()
    return cur.lastrowid


def audit(user_id, action, details=""):
    run("INSERT INTO audit_log(user_id, action, details, created_at) VALUES (?,?,?,?)",
        user_id, action, details, now())


def notify(user_id, body, request_id=None):
    run("INSERT INTO notifications(user_id, request_id, body, created_at) VALUES (?,?,?,?)",
        user_id, request_id, body, now())
