"""Вход, роли, защита форм."""
import hmac
import re
import secrets
from datetime import datetime, timedelta
from functools import wraps

from flask import abort, flash, g, redirect, request, session, url_for

import config
import db

EMAIL_RE = re.compile(r"^[\w.+-]+@[\w-]+\.[\w.-]{2,}$")


def load_user():
    g.user = None
    if session.get("uid"):
        g.user = db.row(
            "SELECT u.*, r.code AS role, r.title AS role_title FROM users u "
            "JOIN roles r ON r.id = u.role_id WHERE u.id = ? AND u.is_active = 1",
            session["uid"])
        if g.user is None:
            session.clear()


def csrf_token() -> str:
    if "csrf" not in session:
        session["csrf"] = secrets.token_hex(16)
    return session["csrf"]


def check_csrf():
    if request.method == "POST":
        sent = request.form.get("csrf", "")
        if not hmac.compare_digest(sent.encode(), session.get("csrf", "").encode()) or not sent:
            abort(400, "Форма устарела. Обновите страницу и отправьте её ещё раз.")


def role_required(*roles):
    """Пускает на страницу только пользователей с указанными ролями."""
    def wrap(view):
        @wraps(view)
        def inner(*args, **kwargs):
            if g.user is None:
                flash("Войдите в личный кабинет, чтобы открыть эту страницу.", "warn")
                return redirect(url_for("auth.login", next=request.path))
            if g.user["role"] not in roles:
                abort(403)
            return view(*args, **kwargs)
        return inner
    return wrap


def home_for(role) -> str:
    return {"client": "client.dashboard", "manager": "staff.dashboard",
            "admin": "admin.dashboard"}[role]


def is_locked(email) -> bool:
    edge = (datetime.now() - timedelta(minutes=config.LOGIN_WINDOW_MIN)).strftime(db.FMT)
    count = db.value("SELECT COUNT(*) FROM login_attempts WHERE email = ? AND created_at > ?",
                     email, edge)
    return count >= config.LOGIN_LIMIT


def password_error(password):
    """Возвращает текст ошибки или None, если пароль подходит."""
    if len(password) < 8:
        return "Пароль должен быть не короче 8 символов."
    if not re.search(r"\d", password) or not re.search(r"[A-Za-zА-Яа-яЁё]", password):
        return "В пароле нужны и буквы, и цифры."
    return None


def safe_next(target) -> bool:
    """Переход после входа разрешён только на страницы этого же сайта."""
    return bool(target) and target.startswith("/") and not target.startswith(("//", "/\\"))
