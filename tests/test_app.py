"""Автоматические тесты. Запуск из папки проекта: python -m unittest -v tests.test_app"""
import io
import re
import sys
import tempfile
import unittest
from datetime import datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import db  # noqa: E402
import security  # noqa: E402
import seed  # noqa: E402
from app import create_app  # noqa: E402
from services import files, workflow  # noqa: E402

PASSWORDS = {email: password for _, email, password, *_ in seed.ACCOUNTS}
CLIENT, MANAGER, ADMIN = "client@ido.example", "manager@ido.example", "admin@ido.example"
PUBLIC = ["/", "/about", "/programs", "/programs/1", "/admission", "/business", "/news", "/news/1", "/faq",
          "/documents", "/contacts", "/feedback", "/privacy", "/help", "/login", "/register"]
CABINET = ["/cabinet/", "/cabinet/requests", "/cabinet/requests/new", "/cabinet/documents", "/cabinet/payments"]
STAFF = ["/staff/", "/staff/requests", "/staff/clients", "/staff/feedback", "/staff/reports"]
ADMIN_PAGES = ["/admin/", "/admin/users", "/admin/programs", "/admin/news", "/admin/faq", "/admin/log", "/admin/backup"]


class Unit(unittest.TestCase):
    """Модульное тестирование: функции без веб-сервера."""

    def test_total_without_discount(self):
        self.assertEqual(workflow.total(20000, 4), 80000)

    def test_total_group_discounts(self):
        self.assertEqual(workflow.total(20000, 5), 90000)
        self.assertEqual(workflow.total(20000, 10), 170000)

    def test_due_date_weekday(self):
        self.assertEqual(workflow.due_date(datetime(2026, 12, 8, 10)), datetime(2026, 12, 9, 10))

    def test_due_date_skips_weekend(self):
        self.assertEqual(workflow.due_date(datetime(2026, 12, 11, 15)), datetime(2026, 12, 14, 15))

    def test_client_can_only_cancel(self):
        self.assertEqual(workflow.allowed("new", "client"), ("cancelled",))
        self.assertEqual(workflow.allowed("payment", "client"), ())

    def test_manager_cannot_cancel(self):
        self.assertNotIn("cancelled", workflow.allowed("work", "manager"))

    def test_password_rules(self):
        self.assertIsNotNone(security.password_error("short1"))
        self.assertIsNotNone(security.password_error("onlyletters"))
        self.assertIsNone(security.password_error("Letters2026"))

    def test_file_checks(self):
        self.assertIsNone(files.check("a.pdf", b"%PDF-1.7"))
        self.assertIsNotNone(files.check("a.exe", b"MZ"))
        self.assertIsNotNone(files.check("a.pdf", b"MZ"))
        self.assertIsNotNone(files.check("a.pdf", b""))
        self.assertIsNotNone(files.check("a.pdf", b"%PDF" + b"0" * 5 * 1024 * 1024))

    def test_safe_next(self):
        self.assertTrue(security.safe_next("/cabinet/"))
        self.assertFalse(security.safe_next("//evil.example"))
        self.assertFalse(security.safe_next("https://evil.example"))


class Web(unittest.TestCase):
    """Общая подготовка: отдельная база и отдельная папка файлов для каждого теста."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.path = Path(self.tmp.name) / "test.db"
        seed.create(self.path)
        self.app = create_app(DB_PATH=self.path, UPLOAD_DIR=Path(self.tmp.name) / "files", TESTING=True)

    def tearDown(self):
        self.tmp.cleanup()

    def query(self, sql, *args):
        con = db.connect(self.path)
        found = con.execute(sql, args).fetchone()
        con.close()
        return found[0] if found else None

    def login(self, email):
        browser = self.app.test_client()
        answer = self.post(browser, "/login", page="/login", email=email, password=PASSWORDS[email])
        self.assertEqual(answer.status_code, 302)
        return browser

    @staticmethod
    def post(browser, url, page="/help", **data):
        """Отправляет форму с токеном, взятым со страницы."""
        html = browser.get(page).get_data(as_text=True)
        found = re.search(r'name="csrf" value="(\w+)"', html)
        if found is None:
            html = browser.get("/feedback").get_data(as_text=True)
            found = re.search(r'name="csrf" value="(\w+)"', html)
        return browser.post(url, data={"csrf": found[1], **data}, content_type="multipart/form-data")


class Integration(Web):
    """Интеграционное тестирование: маршруты, шаблоны и база данных вместе."""

    def test_public_pages(self):
        browser = self.app.test_client()
        for url in PUBLIC:
            answer = browser.get(url)
            self.assertEqual(answer.status_code, 200, url)
            html = answer.get_data(as_text=True)
            self.assertIn('class="crumbs"', html, url)
            self.assertIn("Михтоджев Бехруз Бахромович", html, url)

    def test_registration_creates_client(self):
        browser = self.app.test_client()
        answer = self.post(browser, "/register", full_name="Иванов Иван", email="new@mail.example",
                           password="Password1", password2="Password1", agree="1")
        self.assertEqual(answer.status_code, 302)
        self.assertEqual(self.query("SELECT role_id FROM users WHERE email = 'new@mail.example'"), 1)
        self.assertNotEqual(self.query("SELECT password_hash FROM users WHERE email = 'new@mail.example'"),
                            "Password1")

    def test_duplicate_email(self):
        browser = self.app.test_client()
        answer = self.post(browser, "/register", full_name="Иванов Иван", email=CLIENT,
                           password="Password1", password2="Password1", agree="1")
        self.assertIn("уже зарегистрирован", answer.get_data(as_text=True))

    def test_full_path_of_request(self):
        client, manager = self.login(CLIENT), self.login(MANAGER)
        self.post(client, "/cabinet/requests/new", program="4", people="5", comment="тест")
        rid = self.query("SELECT MAX(id) FROM requests")
        base = f"/staff/requests/{rid}"
        self.post(manager, base + "/assign", manager="2")
        for code in ("docs", "contract", "payment"):
            self.post(manager, base + "/status", status=code)
        self.assertEqual(self.query("SELECT amount FROM invoices WHERE request_id = ?", rid), 90000)
        self.post(manager, base + "/status", status="enrolled")
        self.assertIsNone(self.query("SELECT closed_at FROM requests WHERE id = ?", rid))
        self.post(manager, base + "/paid")
        self.post(manager, base + "/status", status="enrolled")
        self.assertIsNotNone(self.query("SELECT closed_at FROM requests WHERE id = ?", rid))
        self.assertEqual(self.query("SELECT COUNT(*) FROM request_history WHERE request_id = ?", rid), 6)

    def test_status_change_assigns_manager(self):
        manager = self.login(MANAGER)
        self.post(manager, "/staff/requests/11/status", status="work")
        self.assertEqual(self.query("SELECT manager_id FROM requests WHERE id = 11"), 2)

    def test_reject_needs_reason(self):
        manager = self.login(MANAGER)
        self.post(manager, "/staff/requests/11/status", status="rejected")
        self.assertIsNone(self.query("SELECT closed_at FROM requests WHERE id = 11"))

    def test_message_marks_first_reply(self):
        manager = self.login(MANAGER)
        self.post(manager, "/staff/requests/12/message", body="Добрый день")
        self.assertIsNotNone(self.query("SELECT first_reply FROM requests WHERE id = 12"))

    def test_upload_and_download(self):
        client = self.login(CLIENT)
        content = b"%PDF-1.7 test"
        self.post(client, "/cabinet/requests/8/file", kind="Паспорт", file=(io.BytesIO(content), "паспорт.pdf"))
        fid = self.query("SELECT MAX(id) FROM documents")
        self.assertEqual(client.get(f"/cabinet/files/{fid}").data, content)

    def test_office_documents(self):
        client, manager = self.login(CLIENT), self.login(MANAGER)
        for browser, url in ((client, "/cabinet/requests/1/contract.docx"), (client, "/cabinet/requests/1/invoice.docx"),
                             (manager, "/staff/reports/requests.xlsx?from=2020-01-01&to=2100-01-01")):
            answer = browser.get(url)
            self.assertEqual(answer.status_code, 200, url)
            self.assertTrue(answer.data.startswith(b"PK"), url)

    def test_cyrillic_search_ignores_case(self):
        manager = self.login(MANAGER)
        html = manager.get("/staff/clients?q=ВЕКТОР").get_data(as_text=True)
        self.assertIn("Жукова", html)

    def test_closed_request_is_not_overdue(self):
        manager = self.login(MANAGER)
        html = manager.get("/staff/requests?status=cancelled").get_data(as_text=True)
        self.assertNotIn('class="late"', html)

    def test_feedback(self):
        browser = self.app.test_client()
        self.post(browser, "/feedback", name="Анна", email="a@mail.example", topic="Оплата",
                  body="Как получить закрывающие документы?", agree="1")
        self.assertEqual(self.query("SELECT COUNT(*) FROM feedback"), 2)

    def test_backup(self):
        admin = self.login(ADMIN)
        self.post(admin, "/admin/backup")
        self.assertEqual(len(list(self.path.parent.glob("backup_*.db"))), 1)


class Access(Web):
    """Тестирование безопасности: роли, чужие данные, защита форм."""

    def test_guest_is_sent_to_login(self):
        browser = self.app.test_client()
        for url in CABINET + STAFF + ADMIN_PAGES:
            answer = browser.get(url)
            self.assertEqual(answer.status_code, 302, url)
            self.assertIn("/login", answer.location)

    def test_client_rights(self):
        client = self.login(CLIENT)
        for url in CABINET:
            self.assertEqual(client.get(url).status_code, 200, url)
        for url in STAFF + ADMIN_PAGES:
            self.assertEqual(client.get(url).status_code, 403, url)

    def test_manager_rights(self):
        manager = self.login(MANAGER)
        for url in STAFF:
            self.assertEqual(manager.get(url).status_code, 200, url)
        for url in CABINET + ADMIN_PAGES:
            self.assertEqual(manager.get(url).status_code, 403, url)

    def test_admin_rights(self):
        admin = self.login(ADMIN)
        for url in STAFF + ADMIN_PAGES:
            self.assertEqual(admin.get(url).status_code, 200, url)

    def test_staff_has_no_links_to_client_forms(self):
        manager = self.login(MANAGER)
        for url in PUBLIC:
            self.assertNotIn('href="/cabinet/requests/new', manager.get(url).get_data(as_text=True), url)

    def test_foreign_request_is_hidden(self):
        client = self.login(CLIENT)
        for url in ("/cabinet/requests/2", "/cabinet/requests/2/contract.docx", "/cabinet/requests/2/invoice.docx"):
            self.assertEqual(client.get(url).status_code, 404, url)

    def test_foreign_file_is_hidden(self):
        client, other = self.login(CLIENT), self.login("belova@ido.example")
        self.post(client, "/cabinet/requests/8/file", kind="Паспорт", file=(io.BytesIO(b"%PDF-1.7"), "a.pdf"))
        fid = self.query("SELECT MAX(id) FROM documents")
        self.assertEqual(other.get(f"/cabinet/files/{fid}").status_code, 404)

    def test_form_without_token(self):
        client = self.login(CLIENT)
        self.assertEqual(client.post("/cabinet/requests/8/cancel").status_code, 400)
        self.assertIsNone(self.query("SELECT closed_at FROM requests WHERE id = 8"))

    def test_login_lock(self):
        browser = self.app.test_client()
        for _ in range(5):
            self.post(browser, "/login", email=CLIENT, password="wrong")
        answer = self.post(browser, "/login", email=CLIENT, password=PASSWORDS[CLIENT])
        self.assertEqual(answer.status_code, 429)

    def test_sql_injection(self):
        browser = self.app.test_client()
        answer = self.post(browser, "/login", email="' OR 1=1 --", password="x")
        self.assertEqual(answer.status_code, 200)
        manager = self.login(MANAGER)
        self.assertEqual(manager.get("/staff/requests?q=' OR 1=1 --").status_code, 200)
        self.assertIn("Заявок нет", manager.get("/staff/requests?q=' OR 1=1 --").get_data(as_text=True))

    def test_script_is_escaped(self):
        client = self.login(CLIENT)
        self.post(client, "/cabinet/requests/8/message", body="<script>alert(1)</script>")
        self.assertNotIn("<script>alert(1)", client.get("/cabinet/requests/8").get_data(as_text=True))

    def test_blocked_user_loses_access(self):
        client, admin = self.login(CLIENT), self.login(ADMIN)
        self.post(admin, "/admin/users/4", full_name="Петров Алексей", email=CLIENT, role_id="1")
        self.assertEqual(client.get("/cabinet/").status_code, 302)

    def test_admin_cannot_block_self(self):
        admin = self.login(ADMIN)
        self.post(admin, "/admin/users/1", full_name="Орлова Марина", email=ADMIN, role_id="3")
        self.assertEqual(self.query("SELECT is_active FROM users WHERE id = 1"), 1)

    def test_backup_path(self):
        admin = self.login(ADMIN)
        self.assertEqual(admin.get("/admin/backup/test.db").status_code, 404)


if __name__ == "__main__":
    unittest.main()
