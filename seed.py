"""Создание базы данных и демонстрационные данные.

Запуск: python seed.py
Все клиенты, заявки и цены вымышлены и нужны только для показа работы системы.
"""
from datetime import datetime, timedelta

from werkzeug.security import generate_password_hash

import config
import db
from services.workflow import due_date, total

# Учётные записи для проверки работы
ACCOUNTS = [
    (3, "admin@ido.example", "Admin2026!", "Орлова Марина Викторовна", "+7 900 000-00-01", ""),
    (2, "manager@ido.example", "Manager2026!", "Соколов Денис Андреевич", "+7 900 000-00-02", ""),
    (2, "manager2@ido.example", "Manager2026!", "Лебедева Ольга Игоревна", "+7 900 000-00-03", ""),
    (1, "client@ido.example", "Client2026!", "Петров Алексей Сергеевич", "+7 900 000-00-04", ""),
    (1, "company@ido.example", "Client2026!", "Жукова Анна Павловна", "+7 900 000-00-05", "ООО «Вектор»"),
    (1, "belova@ido.example", "Client2026!", "Белова Ирина Олеговна", "+7 900 000-00-06", ""),
    (1, "nazarov@ido.example", "Client2026!", "Назаров Тимур Рустамович", "+7 900 000-00-07", ""),
]

CATEGORIES = ["Информационные технологии", "Экономика и управление", "Дизайн", "Право"]

STATUSES = [
    ("new", "Новая", 0), ("work", "В работе", 0), ("docs", "Ожидает документы", 0),
    ("contract", "Подготовлен договор", 0), ("payment", "Ожидает оплаты", 0),
    ("enrolled", "Зачислен", 1), ("rejected", "Отказ", 1), ("cancelled", "Отменена клиентом", 1),
]

PROGRAMS = [
    (1, "Разработка веб-приложений на Python", "Путь от первой страницы до готового сервиса с базой данных.",
     "Программа охватывает основы языка Python, фреймворк Flask, проектирование баз данных и публикацию приложения.\n"
     "Каждый модуль заканчивается практической работой. Итоговый проект слушатель выбирает сам и защищает перед преподавателями.\n"
     "Нужны уверенные навыки работы с компьютером, опыт программирования не обязателен.", 256, 48000, "Дистанционная"),
    (1, "Основы SQL и анализ данных", "Запросы, отчёты и работа с таблицами для тех, кто принимает решения на основе данных.",
     "Слушатели осваивают выборку, соединение таблиц и агрегатные функции на учебной базе данных.\n"
     "Отдельный модуль посвящён подготовке отчётов и проверке качества данных.", 72, 18000, "Дистанционная"),
    (3, "Веб-дизайн и проектирование интерфейсов", "Прототипы, макеты и проверка интерфейсов на пользователях.",
     "Программа построена вокруг одного учебного проекта: от изучения задачи до адаптивного макета.\n"
     "Рассматриваются сетка, типографика, доступность и передача макета в разработку.", 120, 26000, "Очно-заочная"),
    (2, "Управление проектами", "Планирование сроков, бюджета и рисков на реальных примерах.",
     "Слушатели составляют устав проекта, календарный план и реестр рисков.\n"
     "Отдельно разбираются гибкие подходы и работа с командой.", 72, 20000, "Дистанционная"),
    (2, "Бухгалтерский учёт и налогообложение", "Учёт операций, отчётность и расчёт налогов небольшой организации.",
     "Программа последовательно проводит слушателя от первичных документов до бухгалтерского баланса.\n"
     "Практические задания выполняются в учётной программе.", 256, 39000, "Очно-заочная"),
    (4, "Договорная работа в организации", "Подготовка, проверка и сопровождение договоров.",
     "Рассматриваются существенные условия договора, типичные ошибки и претензионный порядок.\n"
     "Слушатели разбирают примеры договоров и составляют собственный проект.", 40, 14000, "Дистанционная"),
    (1, "Защита персональных данных", "Требования закона № 152-ФЗ и порядок работы с данными клиентов и сотрудников.",
     "Программа помогает описать процессы обработки данных, подготовить локальные документы и оценить риски.\n"
     "Подходит руководителям подразделений и ответственным за обработку данных.", 24, 12000, "Дистанционная"),
]

NEWS = [
    (2, "Заявку на обучение теперь можно подать в личном кабинете",
     "На сайте открыты личные кабинеты. В них можно подать заявку, переписываться с менеджером, загрузить документы и скачать договор.\n"
     "Чтобы создать кабинет, нужны только электронная почта и пароль."),
    (9, "Скидки для групп от пяти человек",
     "При обучении группы от 5 человек действует скидка 10 %, от 10 человек 15 %.\n"
     "Расчёт выполняется автоматически при заполнении заявки."),
    (16, "Новая программа о защите персональных данных",
     "Открыта запись на программу объёмом 24 часа. Она посвящена требованиям закона и подготовке локальных документов.\n"
     "Обучение проходит дистанционно."),
]

FAQ = [
    ("Сколько ждать ответа на заявку?", "Менеджер отвечает в течение одного рабочего дня. Точный срок указан в карточке заявки."),
    ("Можно ли изменить заявку после отправки?", "Напишите об изменениях в переписке. Если заявка больше не нужна, её можно отменить до выставления счёта."),
    ("Какие файлы принимает система?", "PDF, JPG, PNG и DOCX размером до 5 МБ. Один файл загружается за один раз."),
    ("Где скачать договор?", "В разделе «Документы» личного кабинета. Договор появляется после проверки документов."),
    ("Как оформить обучение нескольких сотрудников?", "Укажите в профиле организацию и подайте одну заявку, выбрав нужное количество человек."),
    ("Что делать, если забыт пароль?", "Напишите через форму обратной связи с почты, указанной при регистрации. Администратор задаст новый пароль."),
]

# клиент, программа, людей, дней назад, путь по статусам, менеджер
REQUESTS = [
    (4, 1, 1, 26, ["work", "docs", "contract", "payment", "enrolled"], 2, "Удобнее заниматься вечером"),
    (5, 7, 12, 24, ["work", "docs", "contract", "payment", "enrolled"], 2, "Обучение отдела кадров"),
    (6, 3, 1, 21, ["work", "docs", "contract", "payment", "enrolled"], 3, ""),
    (7, 5, 1, 19, ["work", "rejected"], 3, ""),
    (6, 2, 1, 15, ["cancelled"], None, ""),
    (5, 4, 6, 12, ["work", "docs", "contract", "payment"], 2, "Нужен счёт на организацию"),
    (7, 1, 1, 9, ["work", "docs", "contract"], 3, ""),
    (4, 2, 1, 6, ["work", "docs"], 2, "Есть ли занятия в выходные?"),
    (6, 6, 1, 4, ["work"], 3, ""),
    (7, 4, 2, 3, ["work"], 2, ""),
    (5, 1, 10, 1, [], None, "Просим согласовать график обучения"),
    (6, 7, 1, 0, [], None, ""),
]


def fill(con):
    now = datetime.now().replace(minute=15, second=0, microsecond=0)
    start = (now - timedelta(days=30)).strftime(db.FMT)
    con.executemany("INSERT INTO roles(id, code, title) VALUES (?,?,?)",
                    [(1, "client", "Клиент"), (2, "manager", "Менеджер"), (3, "admin", "Администратор")])
    con.executemany("INSERT INTO statuses(code, title, is_final) VALUES (?,?,?)", STATUSES)
    con.executemany("INSERT INTO categories(title) VALUES (?)", [(c,) for c in CATEGORIES])
    for role, email, password, name, phone, org in ACCOUNTS:
        con.execute("INSERT INTO users(role_id, email, password_hash, full_name, phone, organization, created_at)"
                    " VALUES (?,?,?,?,?,?,?)", (role, email, generate_password_hash(password), name, phone, org, start))
    con.executemany("INSERT INTO programs(category_id, title, summary, description, hours, price, form)"
                    " VALUES (?,?,?,?,?,?,?)", PROGRAMS)
    con.executemany("INSERT INTO news(author_id, title, body, created_at) VALUES (1,?,?,?)",
                    [(t, b, (now - timedelta(days=d)).strftime(db.FMT)) for d, t, b in NEWS])
    con.executemany("INSERT INTO faq(question, answer, position) VALUES (?,?,?)",
                    [(q, a, i) for i, (q, a) in enumerate(FAQ, 1)])
    con.execute("INSERT INTO feedback(name, email, topic, body, created_at) VALUES (?,?,?,?,?)",
                ("Мария", "maria@mail.example", "Выбор программы",
                 "Подскажите, подойдёт ли программа по SQL человеку без опыта программирования?",
                 (now - timedelta(days=1)).strftime(db.FMT)))
    codes = {r["code"]: r["id"] for r in con.execute("SELECT * FROM statuses")}
    for item in REQUESTS:
        add_request(con, now, codes, *item)


def working(moment):
    """Переносит событие на ближайшее рабочее время сотрудника (будни, 9:00-18:00)."""
    if moment.hour >= 18:
        moment = (moment + timedelta(days=1)).replace(hour=10)
    elif moment.hour < 9:
        moment = moment.replace(hour=10)
    while moment.weekday() >= 5:
        moment += timedelta(days=1)
    return moment


def add_request(con, now, codes, client, program, people, days, path, manager, comment):
    created = min((now - timedelta(days=days)).replace(hour=10 + client % 4), now)
    stamp = lambda moment: min(moment, now).strftime(db.FMT)  # noqa: E731
    last = path[-1] if path else "new"
    replied = working(created + timedelta(hours=1 + client % 3)) if manager else None
    moment = created
    rid = con.execute(
        "INSERT INTO requests(client_id, manager_id, program_id, status_id, people, comment, created_at, due_at,"
        " first_reply) VALUES (?,?,?,?,?,?,?,?,?)",
        (client, manager, program, codes[last], people, comment, stamp(created),
         due_date(created).strftime(db.FMT), stamp(replied) if replied else None)).lastrowid
    log = "INSERT INTO request_history(request_id, user_id, status_id, note, created_at) VALUES (?,?,?,?,?)"
    con.execute(log, (rid, client, codes["new"], "Заявка создана", stamp(created)))
    for code in path:
        moment = replied if code == "work" else working(moment + timedelta(hours=21))
        author = client if code == "cancelled" else manager
        note = {"rejected": "Нет документа об образовании", "cancelled": "Отменена клиентом"}.get(code, "")
        con.execute(log, (rid, author, codes[code], note, stamp(moment)))
        if code == "payment":
            price = PROGRAMS[program - 1][5]
            paid = int("enrolled" in path)
            con.execute("INSERT INTO invoices(request_id, number, amount, is_paid, created_at, paid_at)"
                        " VALUES (?,?,?,?,?,?)", (rid, f"ДО-{rid:05d}", total(price, people), paid, stamp(moment),
                                                  stamp(working(moment + timedelta(hours=20))) if paid else None))
    if path and last in ("enrolled", "rejected", "cancelled"):
        con.execute("UPDATE requests SET closed_at = ? WHERE id = ?", (stamp(moment), rid))
    if manager:
        text = "Здравствуйте! Заявка принята в работу. Подготовьте, пожалуйста, копии паспорта и диплома."
        con.execute("INSERT INTO messages(request_id, user_id, body, created_at) VALUES (?,?,?,?)",
                    (rid, manager, text, stamp(replied)))
        con.execute("INSERT INTO messages(request_id, user_id, body, created_at) VALUES (?,?,?,?)",
                    (rid, client, "Спасибо, документы загружу в кабинет.", stamp(replied + timedelta(hours=1))))
        con.execute("INSERT INTO notifications(user_id, request_id, body, created_at) VALUES (?,?,?,?)",
                    (client, rid, f"Ответ менеджера по заявке № {rid}", stamp(replied)))
    else:
        for uid in (2, 3):
            con.execute("INSERT INTO notifications(user_id, request_id, body, created_at) VALUES (?,?,?,?)",
                        (uid, rid, f"Новая заявка № {rid}", stamp(created)))


def create(path):
    """Создаёт новую базу по указанному пути."""
    con = db.connect(path)
    con.executescript((config.BASE_DIR / "schema.sql").read_text(encoding="utf-8"))
    with con:
        fill(con)
    con.close()


def main():
    config.DATA_DIR.mkdir(exist_ok=True)
    if config.DB_PATH.exists():
        config.DB_PATH.unlink()
    create(config.DB_PATH)
    print("База создана:", config.DB_PATH)


if __name__ == "__main__":
    main()
