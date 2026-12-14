"""Личный кабинет клиента."""
from pathlib import Path

from flask import Blueprint, abort, current_app, flash, g, redirect, render_template, request, send_file, url_for

import db
from security import role_required
from services import files, office, workflow

bp = Blueprint("client", __name__, url_prefix="/cabinet")

KINDS = ("Паспорт", "Документ об образовании", "Заявление", "Чек об оплате", "Другое")


def own_request(rid):
    """Заявка текущего клиента; чужая заявка неотличима от несуществующей."""
    req = workflow.load_request(rid)
    if req is None or req["client_id"] != g.user["id"]:
        abort(404)
    return req


def my_requests(limit=-1):
    return db.rows("SELECT q.*, s.code AS status_code, s.title AS status_title, p.title AS program "
                   "FROM requests q JOIN statuses s ON s.id = q.status_id "
                   "JOIN programs p ON p.id = q.program_id WHERE q.client_id = ? "
                   "ORDER BY q.id DESC LIMIT ?", g.user["id"], limit)


@bp.get("/")
@role_required("client")
def dashboard():
    uid = g.user["id"]
    stats = {
        "active": db.value("SELECT COUNT(*) FROM requests q JOIN statuses s ON s.id = q.status_id "
                           "WHERE q.client_id = ? AND s.is_final = 0", uid),
        "done": db.value("SELECT COUNT(*) FROM requests q JOIN statuses s ON s.id = q.status_id "
                         "WHERE q.client_id = ? AND s.code = 'enrolled'", uid),
        "debt": db.value("SELECT COALESCE(SUM(i.amount), 0) FROM invoices i JOIN requests q "
                         "ON q.id = i.request_id WHERE q.client_id = ? AND i.is_paid = 0 "
                         "AND q.closed_at IS NULL", uid),
    }
    return render_template("client/dashboard.html", stats=stats, requests=my_requests(limit=5),
                           notes=db.rows("SELECT * FROM notifications WHERE user_id = ? "
                                         "ORDER BY id DESC LIMIT 5", uid))


@bp.get("/requests")
@role_required("client")
def requests():
    return render_template("client/requests.html", requests=my_requests())


@bp.route("/requests/new", methods=["GET", "POST"])
@role_required("client")
def new_request():
    programs = db.rows("SELECT * FROM programs WHERE is_active = 1 ORDER BY title")
    form = {"program": request.args.get("program", 0, type=int), "people": 1, "comment": ""}
    if request.method == "POST":
        form = {"program": request.form.get("program", 0, type=int),
                "people": request.form.get("people", 0, type=int),
                "comment": request.form.get("comment", "").strip()[:1000]}
        if form["program"] not in {p["id"] for p in programs}:
            flash("Выберите программу из списка.", "err")
        elif not 1 <= form["people"] <= 100:
            flash("Количество человек должно быть от 1 до 100.", "err")
        else:
            rid = workflow.create_request(g.user["id"], form["program"], form["people"], form["comment"])
            flash(f"Заявка № {rid} принята. Менеджер ответит в течение рабочего дня.", "ok")
            return redirect(url_for("client.view_request", rid=rid))
    return render_template("client/new_request.html", programs=programs, form=form)


@bp.get("/requests/<int:rid>")
@role_required("client")
def view_request(rid):
    req = own_request(rid)
    return render_template("client/request.html", q=req, kinds=KINDS,
                           amount=workflow.total(req["price"], req["people"]),
                           can_cancel=bool(workflow.allowed(req["status_code"], "client")),
                           **workflow.details(rid))


@bp.post("/requests/<int:rid>/message")
@role_required("client")
def message(rid):
    req = own_request(rid)
    body = request.form.get("body", "").strip()
    if req["is_final"]:
        flash("Заявка закрыта, написать в неё нельзя.", "err")
    elif not 1 <= len(body) <= 2000:
        flash("Введите текст сообщения (до 2000 символов).", "err")
    else:
        db.run("INSERT INTO messages(request_id, user_id, body, created_at) VALUES (?,?,?,?)",
               rid, g.user["id"], body, db.now())
        if req["manager_id"]:
            db.notify(req["manager_id"], f"Сообщение клиента по заявке № {rid}", rid)
    return redirect(url_for("client.view_request", rid=rid) + "#chat")


@bp.post("/requests/<int:rid>/file")
@role_required("client")
def upload(rid):
    req = own_request(rid)
    kind = request.form.get("kind")
    sent = request.files.get("file")
    if req["is_final"]:
        error = "Заявка закрыта, добавить файл нельзя."
    elif kind not in KINDS or sent is None or not sent.filename:
        error = "Выберите вид документа и файл."
    else:
        error = files.save(sent, rid, g.user["id"], kind)
    if error:
        flash(error, "err")
    else:
        flash("Файл загружен.", "ok")
        if req["manager_id"]:
            db.notify(req["manager_id"], f"Клиент добавил документ к заявке № {rid}", rid)
    return redirect(url_for("client.view_request", rid=rid) + "#files")


@bp.post("/requests/<int:rid>/cancel")
@role_required("client")
def cancel(rid):
    error = workflow.change_status(own_request(rid), "cancelled", g.user, "Отменена клиентом")
    flash(error or "Заявка отменена.", "err" if error else "ok")
    return redirect(url_for("client.view_request", rid=rid))


@bp.get("/documents")
@role_required("client")
def documents():
    return render_template(
        "client/documents.html",
        files=db.rows("SELECT d.*, q.id AS rid FROM documents d JOIN requests q ON q.id = d.request_id "
                      "WHERE q.client_id = ? ORDER BY d.id DESC", g.user["id"]),
        contracts=db.rows("SELECT q.id, p.title AS program, s.title AS status_title FROM requests q "
                          "JOIN programs p ON p.id = q.program_id JOIN statuses s ON s.id = q.status_id "
                          "WHERE q.client_id = ? AND s.code IN ('contract', 'payment', 'enrolled') "
                          "ORDER BY q.id DESC", g.user["id"]))


@bp.get("/payments")
@role_required("client")
def payments():
    return render_template(
        "client/payments.html",
        invoices=db.rows("SELECT i.*, p.title AS program, q.closed_at FROM invoices i "
                         "JOIN requests q ON q.id = i.request_id JOIN programs p ON p.id = q.program_id "
                         "WHERE q.client_id = ? ORDER BY i.id DESC", g.user["id"]))


def visible_request(rid):
    """Заявка, документы которой доступны текущему пользователю."""
    if g.user["role"] == "client":
        return own_request(rid)
    req = workflow.load_request(rid)
    if req is None:
        abort(404)
    return req


@bp.get("/requests/<int:rid>/contract.docx")
@role_required("client", "manager", "admin")
def contract(rid):
    req = visible_request(rid)
    if req["status_code"] not in ("contract", "payment", "enrolled"):
        abort(404)
    return send_file(office.contract(req), as_attachment=True, download_name=f"Договор_{rid}.docx")


@bp.get("/requests/<int:rid>/invoice.docx")
@role_required("client", "manager", "admin")
def invoice(rid):
    req = visible_request(rid)
    inv = db.row("SELECT * FROM invoices WHERE request_id = ?", rid)
    if inv is None:
        abort(404)
    return send_file(office.invoice(req, inv), as_attachment=True, download_name=f"Счёт_{rid}.docx")


@bp.get("/files/<int:fid>")
@role_required("client", "manager", "admin")
def download(fid):
    item = db.row("SELECT d.*, q.client_id FROM documents d JOIN requests q ON q.id = d.request_id "
                  "WHERE d.id = ?", fid)
    if item is None or (g.user["role"] == "client" and item["client_id"] != g.user["id"]):
        abort(404)
    path = Path(current_app.config["UPLOAD_DIR"]) / item["stored_name"]
    if not path.exists():
        abort(404)
    return send_file(path, as_attachment=True, download_name=item["file_name"])
