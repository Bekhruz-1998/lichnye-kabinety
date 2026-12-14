"""Правила движения заявки по статусам и расчёт сроков."""
from datetime import datetime, timedelta

import config
import db

# код текущего статуса -> коды допустимых следующих статусов
TRANSITIONS = {
    "new": ("work", "rejected", "cancelled"),
    "work": ("docs", "contract", "rejected", "cancelled"),
    "docs": ("contract", "rejected", "cancelled"),
    "contract": ("payment", "rejected", "cancelled"),
    "payment": ("enrolled", "rejected"),
    "enrolled": (),
    "rejected": (),
    "cancelled": (),
}


def allowed(code, role):
    """Список статусов, в которые пользователь с данной ролью может перевести заявку."""
    if role == "client":
        return tuple(c for c in TRANSITIONS[code] if c == "cancelled")
    return tuple(c for c in TRANSITIONS[code] if c != "cancelled")


def due_date(created: datetime) -> datetime:
    """Срок первого ответа: 24 часа, выходные дни не учитываются."""
    due = created
    left = config.REPLY_HOURS
    while left > 0:
        due += timedelta(hours=1)
        if due.weekday() < 5:
            left -= 1
    return due


def total(price, people):
    """Стоимость обучения; группе от 5 человек скидка 10 %, от 10 человек 15 %."""
    percent = 15 if people >= 10 else 10 if people >= 5 else 0
    return price * people * (100 - percent) // 100


def create_request(client_id, program_id, people, comment):
    created = datetime.now()
    status = db.value("SELECT id FROM statuses WHERE code = 'new'")
    rid = db.run(
        "INSERT INTO requests(client_id, program_id, status_id, people, comment, created_at, due_at)"
        " VALUES (?,?,?,?,?,?,?)",
        client_id, program_id, status, people, comment,
        created.strftime(db.FMT), due_date(created).strftime(db.FMT))
    db.run("INSERT INTO request_history(request_id, user_id, status_id, note, created_at)"
           " VALUES (?,?,?,?,?)", rid, client_id, status, "Заявка создана", db.now())
    for staff in db.rows("SELECT u.id FROM users u JOIN roles r ON r.id = u.role_id "
                         "WHERE r.code = 'manager' AND u.is_active = 1"):
        db.notify(staff["id"], f"Новая заявка № {rid}", rid)
    return rid


def change_status(req, code, user, note=""):
    """Меняет статус заявки. Возвращает текст ошибки или None."""
    if code not in allowed(req["status_code"], user["role"]):
        return "Такой переход между статусами не предусмотрен."
    status = db.row("SELECT * FROM statuses WHERE code = ?", code)
    if code == "enrolled" and not db.value(
            "SELECT is_paid FROM invoices WHERE request_id = ?", req["id"]):
        return "Зачислить можно только после отметки об оплате счёта."
    closed = db.now() if status["is_final"] else None
    db.run("UPDATE requests SET status_id = ?, closed_at = ? WHERE id = ?",
           status["id"], closed, req["id"])
    if user["role"] == "manager" and req["manager_id"] is None:
        # кто первым изменил статус, тот и отвечает за заявку
        db.run("UPDATE requests SET manager_id = ? WHERE id = ?", user["id"], req["id"])
    if code == "payment":
        amount = total(req["price"], req["people"])
        db.run("INSERT OR IGNORE INTO invoices(request_id, number, amount, created_at)"
               " VALUES (?,?,?,?)", req["id"], f"ДО-{req['id']:05d}", amount, db.now())
    db.run("INSERT INTO request_history(request_id, user_id, status_id, note, created_at)"
           " VALUES (?,?,?,?,?)", req["id"], user["id"], status["id"], note, db.now())
    if user["role"] == "client":
        if req["manager_id"]:
            db.notify(req["manager_id"], f"Клиент отменил заявку № {req['id']}", req["id"])
    else:
        mark_reply(req["id"])
        db.notify(req["client_id"], f"Заявка № {req['id']}: статус «{status['title']}»", req["id"])
    db.audit(user["id"], "Смена статуса", f"Заявка № {req['id']}: {status['title']}")
    return None


def mark_reply(request_id):
    """Фиксирует время первого ответа сотрудника."""
    db.run("UPDATE requests SET first_reply = ? WHERE id = ? AND first_reply IS NULL",
           db.now(), request_id)


def load_request(request_id):
    return db.row(
        "SELECT q.*, s.code AS status_code, s.title AS status_title, s.is_final,"
        " p.title AS program, p.price, p.hours, p.form, c.full_name AS client, c.email AS client_email,"
        " c.phone AS client_phone, c.organization, m.full_name AS manager"
        " FROM requests q JOIN statuses s ON s.id = q.status_id"
        " JOIN programs p ON p.id = q.program_id JOIN users c ON c.id = q.client_id"
        " LEFT JOIN users m ON m.id = q.manager_id WHERE q.id = ?", request_id)


def details(request_id):
    """Переписка, файлы, история и счёт заявки."""
    return {
        "messages": db.rows("SELECT m.*, u.full_name, r.code AS role FROM messages m "
                            "JOIN users u ON u.id = m.user_id JOIN roles r ON r.id = u.role_id "
                            "WHERE m.request_id = ? ORDER BY m.id", request_id),
        "files": db.rows("SELECT d.*, u.full_name FROM documents d JOIN users u ON u.id = d.user_id "
                         "WHERE d.request_id = ? ORDER BY d.id", request_id),
        "history_items": db.rows("SELECT h.*, s.title, s.code, u.full_name FROM request_history h "
                           "JOIN statuses s ON s.id = h.status_id JOIN users u ON u.id = h.user_id "
                           "WHERE h.request_id = ? ORDER BY h.id", request_id),
        "invoice": db.row("SELECT * FROM invoices WHERE request_id = ?", request_id),
    }
