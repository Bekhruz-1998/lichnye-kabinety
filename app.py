"""Точка входа: личные кабинеты клиентов и сотрудников."""
from datetime import datetime

from flask import Flask, g, render_template

import config
import db
import security
from services.office import money


def create_app(**overrides):
    app = Flask(__name__)
    app.config.update(
        SECRET_KEY=config.secret_key(),
        DB_PATH=config.DB_PATH,
        UPLOAD_DIR=config.UPLOAD_DIR,
        MAX_CONTENT_LENGTH=config.MAX_FILE_SIZE + 512 * 1024,
        SESSION_COOKIE_HTTPONLY=True,
        SESSION_COOKIE_SAMESITE="Lax",
    )
    app.config.update(overrides)

    from views import admin, auth, client, public, staff
    for module in (public, auth, client, staff, admin):
        app.register_blueprint(module.bp)

    app.teardown_appcontext(db.close_db)
    app.before_request(security.load_user)
    app.before_request(security.check_csrf)

    @app.after_request
    def headers(response):
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["X-Frame-Options"] = "DENY"
        response.headers["Content-Security-Policy"] = "default-src 'self'; img-src 'self' data:"
        if g.get("user"):
            response.headers["Cache-Control"] = "no-store"
        return response

    @app.context_processor
    def common():
        unread = 0
        if g.get("user"):
            unread = db.value("SELECT COUNT(*) FROM notifications WHERE user_id = ? AND is_read = 0",
                              g.user["id"])
        return {"user": g.get("user"), "csrf": security.csrf_token, "site": config.SITE_NAME,
                "university": config.UNIVERSITY, "author": config.AUTHOR,
                "year": datetime.now().year, "unread": unread, "now": db.now(),
                "home_for": security.home_for}

    app.add_template_filter(money, "money")

    @app.template_filter("dt")
    def format_dt(text, with_time=True):
        if not text:
            return "нет"
        moment = datetime.strptime(text, db.FMT)
        return moment.strftime("%d.%m.%Y %H:%M" if with_time else "%d.%m.%Y")

    def error_page(error):
        titles = {400: "Запрос не принят", 403: "Нет доступа", 404: "Страница не найдена",
                  413: "Файл слишком большой", 500: "Ошибка сервера"}
        texts = {403: "Этот раздел открыт для другой роли.",
                 404: "Проверьте адрес или вернитесь на главную.",
                 413: "Размер файла не должен превышать 5 МБ.",
                 500: "Попробуйте повторить действие позже."}
        code = getattr(error, "code", 500)
        text = texts.get(code) or getattr(error, "description", "")
        return render_template("error.html", code=code, title=titles.get(code, "Ошибка"), text=text), code

    for code in (400, 403, 404, 413, 500):
        app.register_error_handler(code, error_page)
    return app


if __name__ == "__main__":
    if not config.DB_PATH.exists():
        import seed
        seed.main()
    create_app().run(host="127.0.0.1", port=5794, debug=False)
