"""Загрузка и выдача файлов заявки."""
import uuid
from pathlib import Path

from flask import current_app

import config
import db

SIGNATURES = {
    "pdf": b"%PDF",
    "png": b"\x89PNG",
    "jpg": b"\xff\xd8\xff",
    "jpeg": b"\xff\xd8\xff",
    "docx": b"PK\x03\x04",
}


def extension(name) -> str:
    return name.rsplit(".", 1)[-1].lower() if "." in name else ""


def check(name, data):
    """Проверяет расширение, размер и содержимое. Возвращает текст ошибки или None."""
    ext = extension(name)
    if ext not in config.ALLOWED_EXT:
        return "Можно загрузить только PDF, JPG, PNG или DOCX."
    if not data:
        return "Файл пустой."
    if len(data) > config.MAX_FILE_SIZE:
        return "Файл больше 5 МБ."
    if not data.startswith(SIGNATURES[ext]):
        return "Содержимое файла не соответствует его расширению."
    return None


def save(storage, request_id, user_id, kind):
    """Сохраняет файл под случайным именем. Возвращает текст ошибки или None."""
    name = Path((storage.filename or "").replace("\\", "/")).name
    data = storage.read(config.MAX_FILE_SIZE + 1)
    error = check(name, data)
    if error:
        return error
    stored = f"{uuid.uuid4().hex}.{extension(name)}"
    folder = Path(current_app.config["UPLOAD_DIR"])
    folder.mkdir(exist_ok=True)
    (folder / stored).write_bytes(data)
    db.run("INSERT INTO documents(request_id, user_id, kind, file_name, stored_name, size, created_at)"
           " VALUES (?,?,?,?,?,?,?)", request_id, user_id, kind, name, stored, len(data), db.now())
    return None
