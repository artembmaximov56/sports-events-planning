"""Формирование документов: план мероприятий (Excel, Word), протокол
соревнования (Word), список участников (Excel)."""
import io

from django.conf import settings
from django.utils import timezone
from docx import Document as DocxDocument
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.shared import Pt
from openpyxl import Workbook
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter

ORG = 'ЧОУ ВО «Московский университет имени С.Ю. Витте»'
DEPT = 'Отдел молодежной политики и воспитательной деятельности'
MONTHS = ['январь', 'февраль', 'март', 'апрель', 'май', 'июнь', 'июль', 'август', 'сентябрь',
          'октябрь', 'ноябрь', 'декабрь']


def _local(dt):
    return timezone.localtime(dt)


def _xlsx_table(ws, header, rows, first_row):
    """Шапка и строки таблицы Excel с рамками и автошириной столбцов."""
    thin = Side(style='thin', color='999999')
    border = Border(left=thin, right=thin, top=thin, bottom=thin)
    for col, title in enumerate(header, 1):
        c = ws.cell(row=first_row, column=col, value=title)
        c.font = Font(bold=True, color='FFFFFF')
        c.fill = PatternFill('solid', fgColor='1F4E8C')
        c.alignment = Alignment(horizontal='center', vertical='center', wrap_text=True)
        c.border = border
    for r, row in enumerate(rows, first_row + 1):
        for col, value in enumerate(row, 1):
            c = ws.cell(row=r, column=col, value=value)
            c.border = border
            c.alignment = Alignment(vertical='top', wrap_text=True)
    for col in range(1, len(header) + 1):
        width = max(len(str(ws.cell(row=r, column=col).value or ''))
                    for r in range(first_row, first_row + len(rows) + 1))
        ws.column_dimensions[get_column_letter(col)].width = min(max(width + 2, 10), 45)


def _save_xlsx(wb):
    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()


def _save_docx(doc):
    buf = io.BytesIO()
    doc.save(buf)
    return buf.getvalue()


def _new_docx():
    """Документ Word с шрифтом Times New Roman 12 пт."""
    doc = DocxDocument()
    style = doc.styles['Normal']
    style.font.name = 'Times New Roman'
    style.font.size = Pt(12)
    return doc


def _para(doc, text, bold=False, center=False, size=None):
    p = doc.add_paragraph()
    run = p.add_run(text)
    run.bold = bold
    if size:
        run.font.size = Pt(size)
    if center:
        p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    return p


def plan_rows(events):
    rows = []
    for i, e in enumerate(events, 1):
        s, f = _local(e.start_dt), _local(e.end_dt)
        rows.append([i, s.strftime('%d.%m.%Y'), f'{s:%H:%M}–{f:%H:%M}', e.title, e.sport_type.name,
                     e.level.name, e.venue.name, e.max_participants, e.status.name,
                     e.organizer.get_full_name() or e.organizer.username])
    return rows


PLAN_HEADER = ['№', 'Дата', 'Время', 'Мероприятие', 'Вид спорта', 'Уровень', 'Площадка', 'Мест',
               'Статус', 'Ответственный']


def plan_xlsx(events, month):
    """План спортивно-массовых мероприятий на месяц в Excel."""
    wb = Workbook()
    ws = wb.active
    ws.title = 'План'
    ws['A1'] = ORG
    ws['A2'] = f'План спортивно-массовых мероприятий на {MONTHS[month.month - 1]} {month.year} г.'
    ws['A1'].font = Font(bold=True)
    ws['A2'].font = Font(bold=True, size=13)
    _xlsx_table(ws, PLAN_HEADER, plan_rows(events), 4)
    ws.cell(row=len(events) + 6, column=1, value=f'Сформировано: {settings.SYSTEM_NAME}, '
                                                  f'{timezone.localtime():%d.%m.%Y %H:%M}')
    return _save_xlsx(wb)


def plan_docx(events, month):
    """План спортивно-массовых мероприятий на месяц в Word."""
    doc = _new_docx()
    _para(doc, ORG, bold=True, center=True)
    _para(doc, DEPT, center=True)
    _para(doc, f'ПЛАН спортивно-массовых мероприятий на {MONTHS[month.month - 1]} {month.year} г.',
          bold=True, center=True, size=13)
    header = ['№', 'Дата, время', 'Мероприятие', 'Площадка', 'Ответственный']
    table = doc.add_table(rows=1, cols=len(header))
    table.style = 'Table Grid'
    for c, title in zip(table.rows[0].cells, header):
        c.text = title
        c.paragraphs[0].runs[0].bold = True
    for r in plan_rows(events):
        cells = table.add_row().cells
        values = [r[0], f'{r[1]} {r[2]}', f'{r[3]} ({r[4]}, {r[5].lower()})', r[6], r[9]]
        for c, v in zip(cells, values):
            c.text = str(v)
    _para(doc, '')
    _para(doc, 'Начальник отдела молодежной политики и воспитательной деятельности ______________')
    return _save_docx(doc)


def protocol_docx(event):
    """Протокол результатов соревнования в Word."""
    doc = _new_docx()
    s = _local(event.start_dt)
    _para(doc, ORG, bold=True, center=True)
    _para(doc, 'ПРОТОКОЛ', bold=True, center=True, size=14)
    _para(doc, f'соревнования «{event.title}»', center=True)
    _para(doc, f'Вид спорта: {event.sport_type.name}. Дата: {s:%d.%m.%Y}. '
               f'Место проведения: {event.venue.name}, {event.venue.address}.')
    header = ['Место', 'Участник', 'Факультет', 'Результат', 'Очки']
    table = doc.add_table(rows=1, cols=len(header))
    table.style = 'Table Grid'
    for c, title in zip(table.rows[0].cells, header):
        c.text = title
        c.paragraphs[0].runs[0].bold = True
    for r in event.results.all():
        cells = table.add_row().cells
        for c, v in zip(cells, [r.place, r.participant_name, r.faculty.short_name, r.score, r.points]):
            c.text = str(v)
    _para(doc, '')
    chief = event.staff.filter(staff_role='chief').select_related('user').first()
    name = (chief.user.get_full_name() or chief.user.username) if chief else '______________'
    _para(doc, f'Главный судья соревнования ______________ {name}')
    return _save_docx(doc)


def participants_xlsx(event):
    """Список участников мероприятия по заявкам в Excel."""
    wb = Workbook()
    ws = wb.active
    ws.title = 'Участники'
    ws['A1'] = f'Участники: {event.title} ({_local(event.start_dt):%d.%m.%Y})'
    ws['A1'].font = Font(bold=True, size=13)
    rows = []
    for i, a in enumerate(event.applications.select_related('status', 'student__faculty',
                                                             'student__study_group', 'team__faculty'), 1):
        group = a.student.study_group.code if a.student_id and a.student.study_group else ''
        rows.append([i, a.participant_name, a.faculty.name, group, a.status.name,
                     'да' if a.medical_ok else 'нет', _local(a.submitted_at).strftime('%d.%m.%Y %H:%M')])
    _xlsx_table(ws, ['№', 'Участник', 'Факультет', 'Группа', 'Статус заявки', 'Допуск врача',
                     'Подана'], rows, 3)
    return _save_xlsx(wb)
