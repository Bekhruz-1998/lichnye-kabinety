# Личные кабинеты клиентов и сотрудников

Выпускная квалификационная работа. Автор: Михтоджев Бехруз Бахромович.
Адрес сайта: https://bekhruz1998.pythonanywhere.com

Технологии: Python 3.11+, Flask 3.1.3, python-docx 1.2.0, openpyxl 3.1.5, SQLite 3, HTML, CSS, JavaScript. CMS и готовые модули сайта не используются.

## Запуск

```
python -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt
python seed.py      # создаёт базу data/cabinet.db с демонстрационными данными
python app.py       # http://127.0.0.1:5794
```

## Учётные записи

| Роль | Почта | Пароль |
|---|---|---|
| Администратор | admin@ido.example | Admin2026! |
| Менеджер | manager@ido.example | Manager2026! |
| Менеджер | manager2@ido.example | Manager2026! |
| Клиент (частное лицо) | client@ido.example | Client2026! |
| Клиент (организация) | company@ido.example | Client2026! |

Перед открытием сайта для реальных пользователей пароли нужно сменить.

## Основные сценарии

- Клиент: регистрация, подача заявки, загрузка документов, переписка, скачивание договора и счёта.
- Менеджер: отбор заявок, назначение ответственного, смена статуса, отметка об оплате, отчёт в Excel.
- Администратор: пользователи, программы, новости, вопросы, журнал действий, резервные копии.

## Тесты

```
python -m unittest tests.test_app
```

## Размещение на PythonAnywhere (бесплатный тариф)

1. В консоли Bash: `git clone https://github.com/Bekhruz-1998/lichnye-kabinety.git`, `python3.12 -m venv ~/venv`, `~/venv/bin/pip install -r ~/lichnye-kabinety/requirements.txt`.
2. На вкладке Web создать приложение: Manual configuration, Python 3.12, в поле Virtualenv указать путь к `venv`.
3. В файле WSGI добавить папку проекта в `sys.path` и указать `from wsgi import application`.
4. Включить Force HTTPS и нажать Reload. Раз в месяц продлевать сайт кнопкой на вкладке Web.

## Состав

- `app.py` — сборка приложения, `wsgi.py` — запуск на хостинге;
- `views/` — маршруты: сайт, вход, клиент, сотрудник, администратор;
- `services/` — статусы заявок, файлы, документы .docx и .xlsx;
- `schema.sql`, `seed.py`, `data/` — схема, начальные данные и файл базы;
- `templates/`, `static/` — страницы, стили, скрипты;
- `tests/` — автоматические тесты.
