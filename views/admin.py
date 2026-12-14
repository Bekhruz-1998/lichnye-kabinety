"""Панель администратора."""
import sqlite3
from datetime import datetime
from pathlib import Path

from flask import Blueprint, abort, current_app, flash, g, redirect, render_template, request, send_file, url_for
from werkzeug.security import generate_password_hash

import db
import security
from security import role_required

bp = Blueprint("admin", __name__, url_prefix="/admin")


@bp.get("/")
@role_required("admin")
def dashboard():
    stats = {
        "users": db.value("SELECT COUNT(*) FROM users"),
        "requests": db.value("SELECT COUNT(*) FROM requests"),
        "programs": db.value("SELECT COUNT(*) FROM programs WHERE is_active = 1"),
        "paid": db.value("SELECT COALESCE(SUM(amount), 0) FROM invoices WHERE is_paid = 1"),
    }
    return render_template("admin/dashboard.html", stats=stats, log=log_rows(8))


def log_rows(limit):
    return db.rows("SELECT a.*, u.full_name FROM audit_log a LEFT JOIN users u ON u.id = a.user_id "
                   "ORDER BY a.id DESC LIMIT ?", limit)


@bp.get("/users")
@role_required("admin")
def users():
    return render_template("admin/users.html", items=db.rows(
        "SELECT u.*, r.title AS role_title, r.code AS role FROM users u JOIN roles r ON r.id = u.role_id "
        "ORDER BY r.id DESC, u.full_name"))


def user_error(form, password, uid):
    """Проверяет форму пользователя. Возвращает текст ошибки или None."""
    if len(form["full_name"].split()) < 2:
        return "Укажите фамилию и имя полностью."
    if not security.EMAIL_RE.match(form["email"]):
        return "Проверьте адрес электронной почты."
    if not db.value("SELECT 1 FROM roles WHERE id = ?", form["role_id"]):
        return "Выберите роль."
    if uid == g.user["id"] and (not form["is_active"] or form["role_id"] != g.user["role_id"]):
        return "Нельзя отключить себя или сменить себе роль."
    if password or not uid:
        return security.password_error(password)
    return None


@bp.route("/users/new", methods=["GET", "POST"], defaults={"uid": None})
@bp.route("/users/<int:uid>", methods=["GET", "POST"])
@role_required("admin")
def user_form(uid):
    person = db.row("SELECT * FROM users WHERE id = ?", uid) if uid else None
    if uid and person is None:
        abort(404)
    form = dict(person) if person else {"full_name": "", "email": "", "phone": "", "role_id": 2, "is_active": 1}
    if request.method == "POST":
        form.update({k: request.form.get(k, "").strip() for k in ("full_name", "email", "phone")})
        form["email"] = form["email"].lower()
        form["role_id"] = request.form.get("role_id", 0, type=int)
        form["is_active"] = 1 if request.form.get("is_active") else 0
        password = request.form.get("password", "")
        error = user_error(form, password, uid)
        if error is None:
            values = [form[k] for k in ("full_name", "email", "phone", "role_id", "is_active")]
            try:
                if uid:
                    db.run("UPDATE users SET full_name=?, email=?, phone=?, role_id=?, is_active=? WHERE id=?",
                           *values, uid)
                    if password:
                        db.run("UPDATE users SET password_hash = ? WHERE id = ?",
                               generate_password_hash(password), uid)
                else:
                    db.run("INSERT INTO users(full_name, email, phone, role_id, is_active, password_hash,"
                           " created_at) VALUES (?,?,?,?,?,?,?)", *values,
                           generate_password_hash(password), db.now())
            except sqlite3.IntegrityError:
                error = "Пользователь с такой почтой уже есть."
        if error is None:
            db.audit(g.user["id"], "Изменение пользователя" if uid else "Создание пользователя", form["email"])
            flash("Пользователь сохранён.", "ok")
            return redirect(url_for("admin.users"))
        flash(error, "err")
    return render_template("admin/user_form.html", form=form, uid=uid,
                           roles=db.rows("SELECT * FROM roles ORDER BY id"))


@bp.get("/programs")
@role_required("admin")
def programs():
    return render_template("admin/programs.html", items=db.rows(
        "SELECT p.*, c.title AS category, (SELECT COUNT(*) FROM requests q WHERE q.program_id = p.id) AS used "
        "FROM programs p JOIN categories c ON c.id = p.category_id ORDER BY p.is_active DESC, p.title"))


@bp.route("/programs/new", methods=["GET", "POST"], defaults={"pid": None})
@bp.route("/programs/<int:pid>", methods=["GET", "POST"])
@role_required("admin")
def program_form(pid):
    item = db.row("SELECT * FROM programs WHERE id = ?", pid) if pid else None
    if pid and item is None:
        abort(404)
    form = dict(item) if item else {"title": "", "category_id": 1, "summary": "", "description": "",
                                    "hours": 72, "price": 0, "form": "Дистанционная", "is_active": 1}
    if request.method == "POST":
        for key in ("title", "summary", "description", "form"):
            form[key] = request.form.get(key, "").strip()
        for key in ("category_id", "hours", "price"):
            form[key] = request.form.get(key, -1, type=int)
        form["is_active"] = 1 if request.form.get("is_active") else 0
        if not all((form["title"], form["summary"], form["description"], form["form"])):
            flash("Заполните все текстовые поля.", "err")
        elif form["hours"] <= 0 or form["price"] < 0:
            flash("Часы и цена должны быть положительными числами.", "err")
        elif not db.value("SELECT 1 FROM categories WHERE id = ?", form["category_id"]):
            flash("Выберите направление.", "err")
        else:
            values = [form[k] for k in ("title", "category_id", "summary", "description", "hours", "price",
                                        "form", "is_active")]
            if pid:
                db.run("UPDATE programs SET title=?, category_id=?, summary=?, description=?, hours=?, price=?,"
                       " form=?, is_active=? WHERE id=?", *values, pid)
            else:
                db.run("INSERT INTO programs(title, category_id, summary, description, hours, price, form,"
                       " is_active) VALUES (?,?,?,?,?,?,?,?)", *values)
            db.audit(g.user["id"], "Сохранение программы", form["title"])
            flash("Программа сохранена.", "ok")
            return redirect(url_for("admin.programs"))
    return render_template("admin/program_form.html", form=form, pid=pid,
                           categories=db.rows("SELECT * FROM categories ORDER BY title"))


@bp.route("/news", methods=["GET", "POST"])
@role_required("admin")
def news():
    if request.method == "POST":
        if request.form.get("delete"):
            db.run("DELETE FROM news WHERE id = ?", request.form.get("delete", type=int))
            db.audit(g.user["id"], "Удаление новости")
            flash("Новость удалена.", "ok")
            return redirect(url_for("admin.news"))
        title, body = request.form.get("title", "").strip(), request.form.get("body", "").strip()
        if len(title) < 5 or len(body) < 20:
            flash("Заголовок от 5 символов, текст от 20 символов.", "err")
        else:
            db.run("INSERT INTO news(author_id, title, body, created_at) VALUES (?,?,?,?)",
                   g.user["id"], title, body, db.now())
            db.audit(g.user["id"], "Публикация новости", title)
            flash("Новость опубликована.", "ok")
            return redirect(url_for("admin.news"))
    return render_template("admin/news.html", items=db.rows("SELECT * FROM news ORDER BY created_at DESC"))


@bp.route("/faq", methods=["GET", "POST"])
@role_required("admin")
def faq():
    if request.method == "POST":
        if request.form.get("delete"):
            db.run("DELETE FROM faq WHERE id = ?", request.form.get("delete", type=int))
            db.audit(g.user["id"], "Удаление вопроса")
            flash("Вопрос удалён.", "ok")
        else:
            question, answer = request.form.get("question", "").strip(), request.form.get("answer", "").strip()
            if question and answer:
                db.run("INSERT INTO faq(question, answer, position) VALUES (?,?,"
                       "(SELECT COALESCE(MAX(position), 0) + 1 FROM faq))", question, answer)
                db.audit(g.user["id"], "Добавление вопроса", question)
                flash("Вопрос добавлен.", "ok")
            else:
                flash("Заполните вопрос и ответ.", "err")
        return redirect(url_for("admin.faq"))
    return render_template("admin/faq.html", items=db.rows("SELECT * FROM faq ORDER BY position"))


@bp.get("/log")
@role_required("admin")
def log():
    return render_template("admin/log.html", items=log_rows(200))


def backup_files():
    folder = Path(current_app.config["DB_PATH"]).parent
    return sorted(folder.glob("backup_*.db"), reverse=True)


@bp.route("/backup", methods=["GET", "POST"])
@role_required("admin")
def backup():
    if request.method == "POST":
        folder = Path(current_app.config["DB_PATH"]).parent
        name = f"backup_{datetime.now():%Y%m%d_%H%M%S}.db"
        target = sqlite3.connect(folder / name)
        with target:
            db.get_db().backup(target)
        target.close()
        db.audit(g.user["id"], "Резервная копия", name)
        flash(f"Создана копия {name}.", "ok")
        return redirect(url_for("admin.backup"))
    items = [{"name": f.name, "size": f.stat().st_size // 1024} for f in backup_files()]
    return render_template("admin/backup.html", items=items,
                           uploads=db.row("SELECT COUNT(*) AS n, COALESCE(SUM(size), 0) / 1024 AS kb "
                                          "FROM documents"))


@bp.get("/backup/<name>")
@role_required("admin")
def backup_download(name):
    for item in backup_files():
        if item.name == name:
            return send_file(item, as_attachment=True, download_name=name)
    abort(404)
