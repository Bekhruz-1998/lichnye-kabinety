"""Настройки приложения."""
import os
import secrets
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent
DATA_DIR = BASE_DIR / "data"
UPLOAD_DIR = BASE_DIR / "uploads"
DB_PATH = DATA_DIR / "cabinet.db"

AUTHOR = "Михтоджев Бехруз Бахромович"
SITE_NAME = "Институт дополнительного образования"
UNIVERSITY = "ЧОУВО «МУ им. С.Ю. Витте»"

MAX_FILE_SIZE = 5 * 1024 * 1024
ALLOWED_EXT = {"pdf", "jpg", "jpeg", "png", "docx"}
REPLY_HOURS = 24          # норматив первого ответа клиенту
LOGIN_LIMIT = 5           # неудачных попыток входа
LOGIN_WINDOW_MIN = 15     # за сколько минут считаются попытки
PAGE_SIZE = 10


def secret_key() -> str:
    """Ключ подписи сессий: из окружения либо из файла, созданного при первом запуске."""
    if os.environ.get("SECRET_KEY"):
        return os.environ["SECRET_KEY"]
    path = DATA_DIR / "secret.key"
    if not path.exists():
        DATA_DIR.mkdir(exist_ok=True)
        path.write_text(secrets.token_hex(32), encoding="ascii")
    return path.read_text(encoding="ascii")
