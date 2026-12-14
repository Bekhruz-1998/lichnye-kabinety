"""Формирование документов .docx и .xlsx."""
from datetime import datetime
from io import BytesIO

from docx import Document
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.shared import Cm, Pt
from openpyxl import Workbook
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter

import config
from services.workflow import total


def _blank():
    doc = Document()
    style = doc.styles["Normal"]
    style.font.name = "Times New Roman"
    style.font.size = Pt(12)
    section = doc.sections[0]
    section.left_margin, section.right_margin = Cm(3), Cm(1.5)
    section.top_margin = section.bottom_margin = Cm(2)
    return doc


def _title(doc, text):
    p = doc.add_paragraph()
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    p.add_run(text).bold = True


def _pack(doc):
    buf = BytesIO()
    doc.save(buf)
    buf.seek(0)
    return buf


def money(amount) -> str:
    return f"{amount:,}".replace(",", " ")


def contract(req):
    """Проект договора об оказании платных образовательных услуг."""
    doc = _blank()
    _title(doc, f"ДОГОВОР № ДО-{req['id']:05d}")
    _title(doc, "об оказании платных образовательных услуг (проект)")
    doc.add_paragraph(f"г. Москва\t\t\t\t\t\t{datetime.now():%d.%m.%Y}")
    side = req["client"] + (f", {req['organization']}" if req["organization"] else "")
    doc.add_paragraph(f"{config.UNIVERSITY}, именуемое в дальнейшем «Исполнитель», и {side}, "
                      "именуемый(-ая) в дальнейшем «Заказчик», заключили настоящий договор.")
    amount = total(req["price"], req["people"])
    parts = [
        ("1. Предмет договора",
         f"Исполнитель обязуется провести обучение по программе «{req['program']}» объёмом "
         f"{req['hours']} академических часов, форма обучения: {req['form'].lower()}. "
         f"Количество обучающихся: {req['people']}."),
        ("2. Стоимость и порядок оплаты",
         f"Полная стоимость обучения составляет {money(amount)} рублей. "
         "Оплата производится по счёту, размещённому в личном кабинете Заказчика."),
        ("3. Права и обязанности сторон",
         "Исполнитель организует обучение и выдаёт документ о квалификации после итоговой аттестации. "
         "Заказчик предоставляет документы, необходимые для зачисления, и оплачивает обучение."),
        ("4. Обработка персональных данных",
         "Обработка персональных данных ведётся по Федеральному закону от 27.07.2006 № 152-ФЗ."),
    ]
    for head, body in parts:
        doc.add_paragraph().add_run(head).bold = True
        doc.add_paragraph(body)
    doc.add_paragraph("\nИсполнитель: ____________________\n\nЗаказчик: ____________________")
    return _pack(doc)


def invoice(req, inv):
    """Счёт на оплату."""
    doc = _blank()
    _title(doc, f"СЧЁТ № {inv['number']} от {inv['created_at'][:10]}")
    doc.add_paragraph(f"Получатель: {config.UNIVERSITY}")
    doc.add_paragraph(f"Плательщик: {req['organization'] or req['client']}")
    table = doc.add_table(rows=2, cols=4)
    table.style = "Table Grid"
    head = ("Услуга", "Человек", "Цена, руб.", "Сумма, руб.")
    body = (f"Обучение: {req['program']}", str(req["people"]), money(req["price"]), money(inv["amount"]))
    for i in range(4):
        table.cell(0, i).text = head[i]
        table.cell(1, i).text = body[i]
    doc.add_paragraph(f"\nИтого к оплате: {money(inv['amount'])} рублей.")
    return _pack(doc)


def sheet(title, head, body):
    """Таблица .xlsx с шапкой, фильтром и шириной столбцов по содержимому."""
    book = Workbook()
    ws = book.active
    ws.title = title[:31]
    ws.append(head)
    for line in body:
        # строка, начинающаяся с «=», не должна стать формулой
        ws.append([f"'{v}" if isinstance(v, str) and v[:1] in "=+-@" and v[1:] else v for v in line])
    for cell in ws[1]:
        cell.font = Font(bold=True, color="FFFFFF")
        cell.fill = PatternFill("solid", fgColor="1F3A5F")
        cell.alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)
    for i, column in enumerate(ws.columns, 1):
        width = max(len(str(c.value or "")) for c in column)
        ws.column_dimensions[get_column_letter(i)].width = min(max(width + 2, 10), 45)
    ws.auto_filter.ref = ws.dimensions
    ws.freeze_panes = "A2"
    buf = BytesIO()
    book.save(buf)
    buf.seek(0)
    return buf
