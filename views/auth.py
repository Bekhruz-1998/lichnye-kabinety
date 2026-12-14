"""Регистрация, вход, выход, профиль и уведомления."""
import sqlite3

from flask import Blueprint, flash, g, redirect, render_template, request, session, url_for
from werkzeug.security import check_password_hash, generate_password_hash

import db
import security

bp = Blueprint("auth", __name__)

# хеш для несуществующих адресов: время ответа не выдаёт, есть ли такой пользователь
DUMMY = generate_password_hash("no-such-user-0")


@bp.route("/register", methods=["GET", "POST"])
def register():
    if g.user:
        return redirect(url_for(security.home_for(g.user["role"])))
    form = {"full_name": "", "email": "", "phone": "", "organization": ""}
    if request.method == "POST":
        form = {k: request.form.get(k, "").strip() for k in form}
        form["email"] = form["email"].lower()
        password = request.form.get("password", "")
        errors = []
        if len(form["full_name"].split()) < 2:
            errors.append("Укажите фамилию и имя полностью.")
        if not security.EMAIL_RE.match(form["email"]):
            errors.append("Проверьте адрес электронной почты.")
        if security.password_error(password):
            errors.append(security.password_error(password))
        if password != request.form.get("password2", ""):
            errors.append("Пароли не совпадают.")
        if not request.form.get("agree"):
            errors.append("Нужно согласие на обработку персональных данных.")
        if not errors:
            try:
                uid = db.run(
                    "INSERT INTO users(role_id, email, password_hash, full_name, phone, organization, created_at)"
                    " VALUES ((SELECT id FROM roles WHERE code = 'client'),?,?,?,?,?,?)",
                    form["email"], generate_password_hash(password), form["full_name"],
                    form["phone"], form["organization"], db.now())
            except sqlite3.IntegrityError:
                errors.append("Пользователь с такой почтой уже зарегистрирован.")
            else:
                session.clear()
                session["uid"] = uid
                db.audit(uid, "Регистрация", form["email"])
                flash("Кабинет создан. Теперь можно подать заявку.", "ok")
                return redirect(url_for("client.dashboard"))
        for text in errors:
            flash(text, "err")
    return render_template("auth/register.html", form=form)


@bp.route("/login", methods=["GET", "POST"])
def login():
    if g.user:
        return redirect(url_for(security.home_for(g.user["role"])))
    email = ""
    if request.method == "POST":
        email = request.form.get("email", "").strip().lower()
        if security.is_locked(email):
            flash("Слишком много попыток входа. Повторите через 15 минут.", "err")
            return render_template("auth/login.html", email=email), 429
        found = db.row("SELECT u.*, r.code AS role FROM users u JOIN roles r ON r.id = u.role_id "
                       "WHERE u.email = ?", email)
        correct = check_password_hash(found["password_hash"] if found else DUMMY,
                                      request.form.get("password", ""))
        if found and correct and found["is_active"]:
            session.clear()
            session["uid"] = found["id"]
            db.run("DELETE FROM login_attempts WHERE email = ?", email)
            db.audit(found["id"], "Вход в систему")
            target = request.args.get("next", "")
            return redirect(target if security.safe_next(target)
                            else url_for(security.home_for(found["role"])))
        db.run("INSERT INTO login_attempts(email, created_at) VALUES (?,?)", email, db.now())
        flash("Неверная почта или пароль.", "err")
    return render_template("auth/login.html", email=email)


@bp.post("/logout")
def logout():
    if g.user:
        db.audit(g.user["id"], "Выход из системы")
    session.clear()
    return redirect(url_for("public.index"))


@bp.route("/profile", methods=["GET", "POST"])
@security.role_required("client", "manager", "admin")
def profile():
    if request.method == "POST" and request.form.get("form") == "data":
        name = request.form.get("full_name", "").strip()
        if len(name.split()) < 2:
            flash("Укажите фамилию и имя полностью.", "err")
        else:
            db.run("UPDATE users SET full_name = ?, phone = ?, organization = ? WHERE id = ?", name,
                   request.form.get("phone", "").strip(), request.form.get("organization", "").strip(),
                   g.user["id"])
            flash("Данные сохранены.", "ok")
            return redirect(url_for("auth.profile"))
    elif request.method == "POST":
        new = request.form.get("new", "")
        error = security.password_error(new)
        if not check_password_hash(g.user["password_hash"], request.form.get("old", "")):
            error = "Текущий пароль указан неверно."
        elif new != request.form.get("new2", ""):
            error = "Пароли не совпадают."
        if error:
            flash(error, "err")
        else:
            db.run("UPDATE users SET password_hash = ? WHERE id = ?", generate_password_hash(new),
                   g.user["id"])
            db.audit(g.user["id"], "Смена пароля")
            flash("Пароль изменён.", "ok")
            return redirect(url_for("auth.profile"))
    return render_template("auth/profile.html")


@bp.get("/notifications")
@security.role_required("client", "manager", "admin")
def notifications():
    items = db.rows("SELECT * FROM notifications WHERE user_id = ? ORDER BY id DESC LIMIT 50", g.user["id"])
    db.run("UPDATE notifications SET is_read = 1 WHERE user_id = ?", g.user["id"])
    return render_template("auth/notifications.html", items=items)
