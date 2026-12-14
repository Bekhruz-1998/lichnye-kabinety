"""Рабочий кабинет сотрудника."""
from datetime import datetime

from flask import Blueprint, abort, flash, g, redirect, render_template, request, send_file, url_for

import config
import db
from security import role_required
from services import files, office, workflow

bp = Blueprint("staff", __name__, url_prefix="/staff")
STAFF = ("manager", "admin")

COLUMNS = ("SELECT q.*, s.code AS status_code, s.title AS status_title, s.is_final, p.title AS program, "
           "c.full_name AS client, m.full_name AS manager ")
TABLES = ("FROM requests q JOIN statuses s ON s.id = q.status_id JOIN programs p ON p.id = q.program_id "
          "JOIN users c ON c.id = q.client_id LEFT JOIN users m ON m.id = q.manager_id ")


def get_request(rid):
    req = workflow.load_request(rid)
    if req is None:
        abort(404)
    return req


@bp.get("/")
@role_required(*STAFF)
def dashboard():
    joined = "SELECT COUNT(*) FROM requests q JOIN statuses s ON s.id = q.status_id WHERE "
    stats = {
        "new": db.value(joined + "s.code = 'new'"),
        "mine": db.value(joined + "s.is_final = 0 AND q.manager_id = ?", g.user["id"]),
        "late": db.value(joined + "s.is_final = 0 AND q.first_reply IS NULL AND q.due_at < ?", db.now()),
        "feedback": db.value("SELECT COUNT(*) FROM feedback WHERE is_done = 0"),
    }
    urgent = db.rows(COLUMNS + TABLES + "WHERE s.is_final = 0 AND q.first_reply IS NULL "
                     "ORDER BY q.due_at LIMIT 8")
    return render_template("staff/dashboard.html", stats=stats, urgent=urgent)


def filters():
    """Условия отбора заявок из строки запроса."""
    sql, args = "WHERE 1 = 1", []
    status, mine = request.args.get("status", ""), request.args.get("mine", "")
    query = request.args.get("q", "").strip()
    if status:
        sql += " AND s.code = ?"
        args.append(status)
    if mine:
        sql += " AND q.manager_id = ?"
        args.append(g.user["id"])
    if query:
        sql += " AND (instr(ULOWER(c.full_name), ?) OR instr(ULOWER(p.title), ?) OR CAST(q.id AS TEXT) = ?)"
        args += [query.lower(), query.lower(), query]
    return sql, args, {"status": status, "mine": mine, "q": query}


@bp.get("/requests")
@role_required(*STAFF)
def requests():
    where, args, chosen = filters()
    count = db.value("SELECT COUNT(*) " + TABLES + where, *args)
    pages = max(1, -(-count // config.PAGE_SIZE))
    page = min(max(request.args.get("page", 1, type=int), 1), pages)
    items = db.rows(COLUMNS + TABLES + where + " ORDER BY s.is_final, q.id DESC LIMIT ? OFFSET ?",
                    *args, config.PAGE_SIZE, (page - 1) * config.PAGE_SIZE)
    return render_template("staff/requests.html", items=items, chosen=chosen, count=count, page=page,
                           pages=pages, statuses=db.rows("SELECT * FROM statuses ORDER BY id"))


@bp.get("/requests/<int:rid>")
@role_required(*STAFF)
def view_request(rid):
    req = get_request(rid)
    codes = workflow.allowed(req["status_code"], "manager")
    steps = [s for s in db.rows("SELECT * FROM statuses ORDER BY id") if s["code"] in codes]
    managers = db.rows("SELECT u.id, u.full_name FROM users u JOIN roles r ON r.id = u.role_id "
                       "WHERE r.code = 'manager' AND u.is_active = 1 ORDER BY u.full_name")
    return render_template("staff/request.html", q=req, steps=steps, managers=managers,
                           amount=workflow.total(req["price"], req["people"]), **workflow.details(rid))


@bp.post("/requests/<int:rid>/assign")
@role_required(*STAFF)
def assign(rid):
    req = get_request(rid)
    manager = request.form.get("manager", g.user["id"], type=int)
    found = db.row("SELECT u.* FROM users u JOIN roles r ON r.id = u.role_id WHERE u.id = ? "
                   "AND r.code = 'manager' AND u.is_active = 1", manager)
    if found is None:
        flash("Ответственным можно назначить только действующего менеджера.", "err")
    else:
        db.run("UPDATE requests SET manager_id = ? WHERE id = ?", manager, rid)
        if manager != g.user["id"]:
            db.notify(manager, f"Вам назначена заявка № {rid}", rid)
        if req["status_code"] == "new":
            workflow.change_status(req, "work", g.user, f"Ответственный: {found['full_name']}")
        db.audit(g.user["id"], "Назначение ответственного", f"Заявка № {rid}: {found['full_name']}")
        flash("Ответственный назначен.", "ok")
    return redirect(url_for("staff.view_request", rid=rid))


@bp.post("/requests/<int:rid>/status")
@role_required(*STAFF)
def status(rid):
    note = request.form.get("note", "").strip()[:500]
    code = request.form.get("status", "")
    if code == "rejected" and not note:
        error = "Для отказа укажите причину."
    else:
        error = workflow.change_status(get_request(rid), code, g.user, note)
    flash(error or "Статус изменён, клиент получил уведомление.", "err" if error else "ok")
    return redirect(url_for("staff.view_request", rid=rid))


@bp.post("/requests/<int:rid>/message")
@role_required(*STAFF)
def message(rid):
    req = get_request(rid)
    body = request.form.get("body", "").strip()
    if not 1 <= len(body) <= 2000:
        flash("Введите текст сообщения (до 2000 символов).", "err")
    else:
        db.run("INSERT INTO messages(request_id, user_id, body, created_at) VALUES (?,?,?,?)",
               rid, g.user["id"], body, db.now())
        workflow.mark_reply(rid)
        db.notify(req["client_id"], f"Ответ менеджера по заявке № {rid}", rid)
    return redirect(url_for("staff.view_request", rid=rid) + "#chat")


@bp.post("/requests/<int:rid>/file")
@role_required(*STAFF)
def upload(rid):
    req = get_request(rid)
    sent = request.files.get("file")
    if sent is None or not sent.filename:
        error = "Выберите файл."
    else:
        error = files.save(sent, rid, g.user["id"], "От университета")
    if not error:
        db.notify(req["client_id"], f"К заявке № {rid} добавлен документ", rid)
    flash(error or "Файл загружен.", "err" if error else "ok")
    return redirect(url_for("staff.view_request", rid=rid) + "#files")


@bp.post("/requests/<int:rid>/paid")
@role_required(*STAFF)
def paid(rid):
    req = get_request(rid)
    if req["status_code"] != "payment":
        flash("Отметить оплату можно только на этапе «Ожидает оплаты».", "err")
    else:
        db.run("UPDATE invoices SET is_paid = 1, paid_at = ? WHERE request_id = ?", db.now(), rid)
        db.notify(req["client_id"], f"Оплата по заявке № {rid} подтверждена", rid)
        db.audit(g.user["id"], "Подтверждение оплаты", f"Заявка № {rid}")
        flash("Оплата подтверждена.", "ok")
    return redirect(url_for("staff.view_request", rid=rid))


@bp.get("/clients")
@role_required(*STAFF)
def clients():
    query = request.args.get("q", "").strip()
    items = db.rows(
        "SELECT u.*, COUNT(q.id) AS total, SUM(CASE WHEN s.code = 'enrolled' THEN 1 ELSE 0 END) AS done "
        "FROM users u JOIN roles r ON r.id = u.role_id LEFT JOIN requests q ON q.client_id = u.id "
        "LEFT JOIN statuses s ON s.id = q.status_id WHERE r.code = 'client' AND "
        "(? = '' OR instr(ULOWER(u.full_name), ?) OR instr(u.email, ?) OR instr(ULOWER(u.organization), ?)) "
        "GROUP BY u.id ORDER BY u.full_name", query, *[query.lower()] * 3)
    return render_template("staff/clients.html", items=items, query=query)


@bp.get("/clients/<int:cid>")
@role_required(*STAFF)
def client(cid):
    person = db.row("SELECT u.* FROM users u JOIN roles r ON r.id = u.role_id "
                    "WHERE u.id = ? AND r.code = 'client'", cid)
    if person is None:
        abort(404)
    items = db.rows(COLUMNS + TABLES + "WHERE q.client_id = ? ORDER BY q.id DESC", cid)
    return render_template("staff/client.html", c=person, items=items)


@bp.route("/feedback", methods=["GET", "POST"])
@role_required(*STAFF)
def feedback():
    if request.method == "POST":
        fid = request.form.get("id", 0, type=int)
        db.run("UPDATE feedback SET is_done = 1, answered_by = ? WHERE id = ?", g.user["id"], fid)
        db.audit(g.user["id"], "Обработка обращения", f"Обращение № {fid}")
        flash("Обращение отмечено как обработанное.", "ok")
        return redirect(url_for("staff.feedback"))
    return render_template("staff/feedback.html", items=db.rows(
        "SELECT f.*, u.full_name AS worker FROM feedback f LEFT JOIN users u ON u.id = f.answered_by "
        "ORDER BY f.is_done, f.id DESC"))


def period():
    """Период отчёта; при неверных датах берётся текущий месяц."""
    today = datetime.now()
    try:
        start = datetime.strptime(request.args["from"], "%Y-%m-%d")
        end = datetime.strptime(request.args["to"], "%Y-%m-%d")
        if start > end:
            start, end = end, start
    except (KeyError, ValueError):
        start, end = today.replace(day=1), today
    return start.strftime("%Y-%m-%d"), end.strftime("%Y-%m-%d")


@bp.get("/reports")
@role_required(*STAFF)
def reports():
    start, end = period()
    span = "date(q.created_at) BETWEEN ? AND ?"
    by_status = db.rows("SELECT s.title, s.code, COUNT(q.id) AS n FROM statuses s LEFT JOIN requests q "
                        f"ON q.status_id = s.id AND {span} GROUP BY s.id ORDER BY s.id", start, end)
    by_program = db.rows("SELECT p.title, COUNT(*) AS n, SUM(q.people) AS people, "
                         "COALESCE(SUM(CASE WHEN i.is_paid = 1 THEN i.amount END), 0) AS paid "
                         "FROM requests q JOIN programs p ON p.id = q.program_id "
                         f"LEFT JOIN invoices i ON i.request_id = q.id WHERE {span} "
                         "GROUP BY p.id ORDER BY n DESC, p.title", start, end)
    speed = db.row("SELECT COUNT(*) AS n, AVG((julianday(q.first_reply) - julianday(q.created_at)) * 24) AS hours,"
                   " AVG(CASE WHEN q.first_reply <= q.due_at THEN 100.0 ELSE 0 END) AS in_time "
                   f"FROM requests q WHERE q.first_reply IS NOT NULL AND {span}", start, end)
    top = max([r["n"] for r in by_status] + [1])
    return render_template("staff/reports.html", start=start, end=end, by_status=by_status,
                           by_program=by_program, speed=speed, top=top)


@bp.get("/reports/requests.xlsx")
@role_required(*STAFF)
def report_xlsx():
    start, end = period()
    data = db.rows("SELECT q.id, q.created_at, c.full_name, c.organization, p.title, q.people, "
                   "s.title, m.full_name, i.amount, i.is_paid " + TABLES +
                   "LEFT JOIN invoices i ON i.request_id = q.id "
                   "WHERE date(q.created_at) BETWEEN ? AND ? ORDER BY q.id", start, end)
    body = [list(r)[:7] + [r[7] or "", r[8] or 0, "да" if r[9] else "нет"] for r in data]
    head = ["№", "Создана", "Клиент", "Организация", "Программа", "Человек", "Статус", "Ответственный",
            "Счёт, руб.", "Оплачен"]
    db.audit(g.user["id"], "Выгрузка отчёта", f"{start} — {end}")
    return send_file(office.sheet("Заявки", head, body), as_attachment=True,
                     download_name=f"Заявки_{start}_{end}.xlsx")
