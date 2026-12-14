"""Открытые страницы сайта."""
from flask import Blueprint, abort, flash, g, redirect, render_template, request, url_for

import config
import db
import security

bp = Blueprint("public", __name__)

TOPICS = ("Выбор программы", "Документы и зачисление", "Оплата", "Работа личного кабинета", "Другое")


@bp.get("/")
def index():
    return render_template(
        "public/index.html",
        programs=db.rows("SELECT p.*, c.title AS category FROM programs p JOIN categories c "
                         "ON c.id = p.category_id WHERE p.is_active = 1 ORDER BY p.id LIMIT 3"),
        news=db.rows("SELECT * FROM news ORDER BY created_at DESC LIMIT 3"))


@bp.get("/about")
def about():
    return render_template("public/about.html")


@bp.get("/programs")
def programs():
    category = request.args.get("category", type=int)
    query = request.args.get("q", "").strip()
    sql = ("SELECT p.*, c.title AS category FROM programs p JOIN categories c ON c.id = p.category_id "
           "WHERE p.is_active = 1")
    args = []
    if category:
        sql += " AND p.category_id = ?"
        args.append(category)
    if query:
        sql += " AND (instr(ULOWER(p.title), ?) OR instr(ULOWER(p.summary), ?))"
        args += [query.lower()] * 2
    return render_template("public/programs.html", programs=db.rows(sql + " ORDER BY p.title", *args),
                           categories=db.rows("SELECT * FROM categories ORDER BY title"),
                           category=category, query=query)


@bp.get("/programs/<int:pid>")
def program(pid):
    item = db.row("SELECT p.*, c.title AS category FROM programs p JOIN categories c "
                  "ON c.id = p.category_id WHERE p.id = ? AND p.is_active = 1", pid)
    if item is None:
        abort(404)
    return render_template("public/program.html", p=item)


@bp.get("/admission")
def admission():
    return render_template("public/admission.html")


@bp.get("/business")
def business():
    return render_template("public/business.html")


@bp.get("/news")
def news():
    return render_template("public/news.html", news=db.rows("SELECT * FROM news ORDER BY created_at DESC"))


@bp.get("/news/<int:nid>")
def news_item(nid):
    item = db.row("SELECT * FROM news WHERE id = ?", nid)
    if item is None:
        abort(404)
    return render_template("public/news_item.html", n=item)


@bp.get("/faq")
def faq():
    return render_template("public/faq.html", items=db.rows("SELECT * FROM faq ORDER BY position, id"))


@bp.get("/documents")
def documents():
    return render_template("public/documents.html")


@bp.get("/contacts")
def contacts():
    return render_template("public/contacts.html")


@bp.get("/privacy")
def privacy():
    return render_template("public/privacy.html")


@bp.get("/help")
def help_page():
    return render_template("public/help.html", limit=config.LOGIN_LIMIT, window=config.LOGIN_WINDOW_MIN)


@bp.route("/feedback", methods=["GET", "POST"])
def feedback():
    form = {"name": g.user["full_name"] if g.user else "", "email": g.user["email"] if g.user else "",
            "topic": TOPICS[0], "body": ""}
    if request.method == "POST":
        form = {k: request.form.get(k, "").strip() for k in form}
        errors = []
        if not 2 <= len(form["name"]) <= 120:
            errors.append("Укажите имя.")
        if not security.EMAIL_RE.match(form["email"]):
            errors.append("Проверьте адрес электронной почты.")
        if form["topic"] not in TOPICS:
            errors.append("Выберите тему из списка.")
        if not 10 <= len(form["body"]) <= 2000:
            errors.append("Текст обращения должен содержать от 10 до 2000 символов.")
        if not request.form.get("agree"):
            errors.append("Нужно согласие на обработку персональных данных.")
        if not errors:
            db.run("INSERT INTO feedback(name, email, topic, body, created_at) VALUES (?,?,?,?,?)",
                   form["name"], form["email"], form["topic"], form["body"], db.now())
            flash("Обращение отправлено. Ответ придёт на указанную почту.", "ok")
            return redirect(url_for("public.feedback"))
        for text in errors:
            flash(text, "err")
    return render_template("public/feedback.html", form=form, topics=TOPICS)
