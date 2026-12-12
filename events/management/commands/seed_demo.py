"""Заполнение базы демонстрационными данными на 2026/27 учебный год.

Запуск: python manage.py seed_demo --reset
Данные вымышленные, кроме названий факультетов и двух залов Университета
(сведения с официального сайта, раздел «Сведения об образовательной организации»).
Генератор случайных чисел с фиксированным зерном: результат повторяется."""
import datetime
import io
import random
import shutil

from django.conf import settings
from django.contrib.auth import get_user_model
from django.contrib.auth.hashers import make_password
from django.contrib.auth.models import Group
from django.core.files.base import ContentFile
from django.core.management.base import BaseCommand
from django.db import transaction
from django.utils import timezone
from docx import Document as DocxDocument

from core.models import (ActionLog, Document, Faculty, Feedback, News, Notification, StudentProfile,
                         StudyGroup)
from events.models import (POINTS_BY_PLACE, Application, ApplicationStatus, Event, EventLevel,
                           EventStaff, EventStatus, Result, SportType, Team, TeamMember, Venue,
                           VenueBooking)

User = get_user_model()
TODAY = datetime.date(2026, 12, 9)  # «сегодня» для демонстрации

FACULTIES = [
    ('Факультет управления', 'ФУ'), ('Факультет экономики и финансов', 'ФЭиФ'),
    ('Юридический факультет', 'ЮФ'), ('Факультет информационных технологий', 'ФИТ'),
    ('Факультет психолого-педагогического образования', 'ФППО'),
    ('Колледж (факультет СПО)', 'Колледж'),
]
SPORTS = [  # название, группа, командный, значок, описание
    ('Мини-футбол', 'game', True, '⚽', 'Футзал 5 на 5 в спортивном зале.'),
    ('Баскетбол', 'game', True, '🏀', 'Классический баскетбол и стритбол 3 на 3.'),
    ('Волейбол', 'game', True, '🏐', 'Смешанные команды по 6 человек.'),
    ('Настольный теннис', 'game', False, '🏓', 'Одиночный разряд, олимпийская система.'),
    ('Бадминтон', 'game', False, '🏸', 'Одиночный и парный разряды.'),
    ('Шахматы', 'mind', False, '♟', 'Быстрые шахматы, швейцарская система.'),
    ('Дартс', 'game', False, '🎯', 'Игра «501», личное первенство.'),
    ('Армрестлинг', 'power', False, '💪', 'Весовые категории, правая и левая рука.'),
    ('Пауэрлифтинг', 'power', False, '🏋', 'Жим лежа, соревнования в тренажерном зале.'),
    ('Легкая атлетика', 'cycle', False, '🏃', 'Кроссы, эстафеты, забеги на стадионе.'),
    ('Комплекс ГТО', 'gto', False, '🥇', 'Выполнение нормативов комплекса «Готов к труду и обороне».'),
    ('Фитнес', 'fitness', False, '🤸', 'Групповые фитнес-тренировки и марафоны.'),
    ('Киберспорт', 'cyber', True, '🎮', 'Командные турниры по киберспортивным дисциплинам.'),
]
LEVELS = [('Внутривузовское', 'univ', 'Для всех студентов Университета', False),
          ('Межфакультетское', 'interfac', 'Спартакиада факультетов', False),
          ('Межвузовское', 'interuniv', 'С участием команд других вузов', True),
          ('Городское', 'city', 'Мероприятия города Москвы', True)]
STATUSES = [('Черновик', 'draft', '#9aa3b2', False), ('На согласовании', 'review', '#d68910', False),
            ('Утверждено', 'approved', '#1f4e8c', False),
            ('Регистрация открыта', 'registration', '#16a085', False),
            ('Проводится', 'running', '#8e44ad', False), ('Завершено', 'finished', '#2e8b57', True),
            ('Отменено', 'cancelled', '#c0392b', True)]
APP_STATUSES = [('Подана', 'submitted', '#d68910', True), ('Принята', 'accepted', '#2e8b57', True),
                ('Отклонена', 'rejected', '#c0392b', False), ('Отозвана', 'withdrawn', '#9aa3b2', False)]
LAST_M = ['Иванов', 'Смирнов', 'Кузнецов', 'Попов', 'Васильев', 'Петров', 'Соколов', 'Михайлов',
          'Новиков', 'Федоров', 'Морозов', 'Волков', 'Алексеев', 'Лебедев', 'Семенов', 'Егоров',
          'Павлов', 'Козлов', 'Степанов', 'Николаев', 'Орлов', 'Андреев', 'Макаров', 'Никитин',
          'Захаров', 'Зайцев', 'Соловьев', 'Борисов', 'Яковлев', 'Григорьев']
FIRST_M = ['Александр', 'Дмитрий', 'Максим', 'Сергей', 'Андрей', 'Алексей', 'Артем', 'Илья',
           'Кирилл', 'Михаил', 'Никита', 'Матвей', 'Роман', 'Егор', 'Иван', 'Тимур']
FIRST_F = ['Анастасия', 'Мария', 'Анна', 'Виктория', 'Екатерина', 'Наталья', 'Дарья', 'Алина',
           'Полина', 'Ксения', 'Софья', 'Елизавета', 'Валерия', 'Юлия', 'Ольга', 'Арина']
MIDDLE = ['Александров', 'Дмитриев', 'Сергеев', 'Андреев', 'Алексеев', 'Игорев', 'Олегов',
          'Владимиров', 'Николаев', 'Викторов', 'Михайлов', 'Павлов']


def aware(d, h, m=0):
    return timezone.make_aware(datetime.datetime.combine(d, datetime.time(h, m)))


def docx_bytes(title, lines):
    """Небольшой документ Word для демонстрационных положений."""
    doc = DocxDocument()
    doc.add_heading(title, level=1)
    for line in lines:
        doc.add_paragraph(line)
    buf = io.BytesIO()
    doc.save(buf)
    return buf.getvalue()


class Command(BaseCommand):
    help = 'Заполняет базу демонстрационными данными (2026/27 учебный год)'

    def add_arguments(self, parser):
        parser.add_argument('--reset', action='store_true', help='Очистить данные перед заполнением')

    @transaction.atomic
    def handle(self, *args, **opts):
        rnd = random.Random(218)
        if opts['reset']:
            for model in (ActionLog, Notification, Feedback, Document, News, Result, EventStaff,
                          Application, VenueBooking, Event, TeamMember, Team, StudentProfile,
                          StudyGroup, Faculty, Venue, SportType, EventLevel, EventStatus,
                          ApplicationStatus):
                model.objects.all().delete()
            User.objects.all().delete()
            # Загруженные ранее демонстрационные файлы тоже удаляются
            for sub in ('regulations', 'documents'):
                shutil.rmtree(settings.MEDIA_ROOT / sub, ignore_errors=True)

        groups = {name: Group.objects.get_or_create(name=name)[0]
                  for name in ('Администратор', 'Организатор', 'Судья', 'Студент')}

        # --- Справочники ---
        faculties = [Faculty.objects.create(name=n, short_name=s, sort_order=i,
                                            dean_office_phone='+7 (495) 500-03-63')
                     for i, (n, s) in enumerate(FACULTIES)]
        sports = {n: SportType.objects.create(name=n, category=c, is_team=t, icon=ic, description=d)
                  for n, c, t, ic, d in SPORTS}
        levels = {c: EventLevel.objects.create(name=n, code=c, description=d, sort_order=i, is_external=e)
                  for i, (n, c, d, e) in enumerate(LEVELS)}
        statuses = {c: EventStatus.objects.create(name=n, code=c, color=col, sort_order=i, is_final=f)
                    for i, (n, c, col, f) in enumerate(STATUSES)}
        app_st = {c: ApplicationStatus.objects.create(name=n, code=c, color=col, counts_as_place=p, sort_order=i)
                  for i, (n, c, col, p) in enumerate(APP_STATUSES)}

        t = datetime.time
        hall = Venue.objects.create(
            name='Спортивный зал (Автозаводская)', address='г. Москва, ул. Автозаводская, д. 2',
            area_m2=745, capacity=120, venue_type='hall', opening_time=t(8), closing_time=t(22),
            description='Основной спортивный зал Университета: игровые виды спорта, сдача нормативов, '
                        'спортивные праздники. Используется и для занятий физической культурой.')
        gym = Venue.objects.create(
            name='Тренажерный зал (Кожуховский)', address='г. Москва, 2-й Кожуховский пр-д, д. 12, стр. 2',
            area_m2=60, capacity=15, venue_type='gym', opening_time=t(9), closing_time=t(21),
            description='Тренажерный зал Университета: силовые виды, фитнес.')
        stadium = Venue.objects.create(
            name='Арендуемый стадион (внешняя площадка)', address='г. Москва, по договору аренды',
            capacity=300, venue_type='stadium', is_external=True, opening_time=t(8), closing_time=t(22),
            description='Внешняя площадка для легкой атлетики и уличных видов (демонстрационная запись).')
        online = Venue.objects.create(
            name='Онлайн-площадка', address='дистанционно', capacity=200, venue_type='online',
            is_external=True, opening_time=t(0), closing_time=t(23, 59),
            description='Дистанционные турниры (шахматы онлайн, киберспорт).')

        # --- Пользователи ---
        hashes = {}  # хеш пароля считается один раз на пароль: так заполнение идет быстрее

        def make_user(username, password, first, last, group, staff=False):
            if password not in hashes:
                hashes[password] = make_password(password)
            u = User.objects.create(username=username, password=hashes[password], first_name=first,
                                    last_name=last, email=f'{username}@example.invalid')
            u.groups.add(groups[group])
            if staff:
                u.is_staff = u.is_superuser = True
                u.save()
            return u

        admin = make_user('admin', 'Admin2026!', 'Сергей', 'Белов', 'Администратор', staff=True)
        organizer = make_user('organizer', 'Org2026!', 'Анна', 'Климова', 'Организатор')
        org2 = make_user('organizer2', 'Org2026!', 'Павел', 'Громов', 'Организатор')
        judges = [make_user(f'judge{i}', 'Judge2026!', f, l, 'Судья')
                  for i, (f, l) in enumerate([('Олег', 'Тарасов'), ('Ирина', 'Белова'),
                                              ('Виктор', 'Крылов'), ('Елена', 'Мельникова')], 1)]

        # --- Группы и студенты ---
        study_groups = []
        for fac in faculties:
            for course in range(1, 5 if fac.short_name != 'Колледж' else 4):
                for n in (1, 2):
                    if len(study_groups) and rnd.random() < 0.2:
                        continue
                    code = f'{fac.short_name}-{course}{n}-26' if course == 1 else f'{fac.short_name}-{course}{n}'
                    study_groups.append(StudyGroup.objects.create(code=code, faculty=fac, course=course,
                                                                  form='och' if rnd.random() < 0.8 else 'ochzaoch'))
        students = []
        for i in range(300):
            g = rnd.choice(study_groups)
            male = rnd.random() < 0.55
            last = rnd.choice(LAST_M) + ('' if male else 'а')
            first = rnd.choice(FIRST_M if male else FIRST_F)
            middle = rnd.choice(MIDDLE) + ('ич' if male else 'на')
            username = 'student' if i == 0 else f'st{i:03d}'
            u = make_user(username, 'Stud2026!', first, last, 'Студент')
            students.append(StudentProfile.objects.create(
                user=u, last_name=last, first_name=first, middle_name=middle, faculty=g.faculty,
                study_group=g, course=g.course, phone=f'+7 (9{rnd.randint(10, 99)}) {rnd.randint(100, 999)}-{rnd.randint(10, 99)}-{rnd.randint(10, 99)}',
                birth_date=datetime.date(2008 - g.course - rnd.randint(0, 2), rnd.randint(1, 12), rnd.randint(1, 28)),
                gto_badge=rnd.random() < 0.18))
        me = students[0]

        # --- Команды: по командным видам у каждого факультета ---
        teams = []
        for fac in faculties:
            fac_students = [s for s in students if s.faculty == fac]
            for sport_name, size in (('Мини-футбол', 7), ('Баскетбол', 6), ('Волейбол', 7), ('Киберспорт', 5)):
                if sport_name == 'Киберспорт' and fac.short_name not in ('ФИТ', 'ФЭиФ', 'Колледж'):
                    continue
                members = rnd.sample(fac_students, min(size, len(fac_students)))
                if sport_name == 'Мини-футбол' and fac == me.faculty and me not in members:
                    members[0] = me  # демо-студент – капитан сборной по мини-футболу
                team = Team.objects.create(name=f'{fac.short_name} – {sport_name.lower()}',
                                           sport_type=sports[sport_name], faculty=fac, captain=members[0],
                                           description=f'Сборная команда ({fac.name}).')
                for j, s in enumerate(members):
                    TeamMember.objects.create(team=team, student=s, role='captain' if j == 0 else
                                              ('reserve' if j >= size - 1 else 'player'))
                teams.append(team)

        # --- Мероприятия учебного года ---
        plan = [  # (месяц, день, вид, название, уровень, площадка, часы, формат)
            (9, 12, 'Легкая атлетика', 'Осенний кросс первокурсников', 'univ', stadium, (10, 14), 'personal'),
            (9, 19, 'Комплекс ГТО', 'Сдача нормативов ГТО: сентябрьская сессия', 'univ', hall, (11, 16), 'personal'),
            (9, 26, 'Мини-футбол', 'Кубок первокурсника по мини-футболу', 'interfac', hall, (12, 18), 'team'),
            (10, 3, 'Шахматы', 'Турнир по быстрым шахматам «Осенний гамбит»', 'univ', online, (15, 19), 'personal'),
            (10, 10, 'Волейбол', 'Спартакиада факультетов: волейбол', 'interfac', hall, (12, 18), 'team'),
            (10, 17, 'Настольный теннис', 'Первенство Университета по настольному теннису', 'univ', hall, (11, 17), 'personal'),
            (10, 24, 'Пауэрлифтинг', 'Открытый турнир по жиму лежа', 'univ', gym, (12, 16), 'personal'),
            (10, 31, 'Дартс', 'Турнир по дартсу «Точно в цель»', 'univ', hall, (15, 19), 'personal'),
            (11, 7, 'Баскетбол', 'Спартакиада факультетов: баскетбол', 'interfac', hall, (12, 18), 'team'),
            (11, 14, 'Армрестлинг', 'Первенство по армрестлингу', 'univ', gym, (13, 17), 'personal'),
            (11, 21, 'Киберспорт', 'Кибертурнир Университета Витте', 'univ', online, (14, 21), 'team'),
            (11, 28, 'Мини-футбол', 'Межвузовский турнир по мини-футболу', 'interuniv', hall, (11, 19), 'team'),
            (11, 30, 'Фитнес', 'Фитнес-марафон «Здоровая осень»', 'univ', gym, (17, 19), 'personal'),
            (12, 5, 'Бадминтон', 'Первенство по бадминтону', 'univ', hall, (12, 17), 'personal'),
            (12, 12, 'Волейбол', 'Новогодний турнир по волейболу', 'interfac', hall, (12, 18), 'team'),
            (12, 13, 'Комплекс ГТО', 'Сдача нормативов ГТО: декабрьская сессия', 'univ', hall, (11, 15), 'personal'),
            (12, 19, 'Шахматы', 'Блиц-турнир «Новогодняя партия»', 'univ', online, (16, 19), 'personal'),
            (12, 20, 'Мини-футбол', 'Новогодний кубок по мини-футболу', 'interfac', hall, (12, 18), 'team'),
            (2, 13, 'Баскетбол', 'Стритбол 3 на 3', 'univ', hall, (12, 17), 'team'),
            (2, 20, 'Настольный теннис', 'Кубок защитника Отечества по настольному теннису', 'univ', hall, (12, 17), 'personal'),
            (2, 27, 'Пауэрлифтинг', 'Зимнее первенство по жиму лежа', 'univ', gym, (12, 16), 'personal'),
            (3, 6, 'Волейбол', 'Весенний турнир по волейболу', 'interfac', hall, (12, 18), 'team'),
            (3, 13, 'Дартс', 'Весенний турнир по дартсу', 'univ', hall, (15, 19), 'personal'),
            (3, 20, 'Киберспорт', 'Межвузовский кибертурнир', 'interuniv', online, (14, 21), 'team'),
            (3, 27, 'Комплекс ГТО', 'Сдача нормативов ГТО: мартовская сессия', 'univ', hall, (11, 16), 'personal'),
            (4, 3, 'Армрестлинг', 'Весеннее первенство по армрестлингу', 'univ', gym, (13, 17), 'personal'),
            (4, 10, 'Мини-футбол', 'Спартакиада факультетов: мини-футбол', 'interfac', hall, (11, 19), 'team'),
            (4, 17, 'Бадминтон', 'Парный турнир по бадминтону', 'univ', hall, (12, 17), 'personal'),
            (4, 24, 'Легкая атлетика', 'Весенняя эстафета', 'city', stadium, (10, 14), 'personal'),
            (5, 8, 'Легкая атлетика', 'Забег Победы', 'univ', stadium, (10, 13), 'personal'),
            (5, 15, 'Шахматы', 'Финал шахматной лиги Университета', 'univ', online, (15, 20), 'personal'),
            (5, 22, 'Баскетбол', 'Финал спартакиады: баскетбол', 'interfac', hall, (12, 18), 'team'),
            (5, 29, 'Фитнес', 'Спортивный праздник «Витте в движении»', 'univ', hall, (12, 17), 'personal'),
            (6, 5, 'Комплекс ГТО', 'Сдача нормативов ГТО: летняя сессия', 'univ', stadium, (10, 14), 'personal'),
            (9, 5, 'Фитнес', 'День здоровья для первокурсников', 'univ', hall, (12, 16), 'personal'),
            (10, 14, 'Комплекс ГТО', 'Нормативы ГТО для студентов колледжа', 'univ', hall, (14, 17), 'personal'),
            (11, 18, 'Легкая атлетика', 'Городская студенческая эстафета', 'city', stadium, (11, 15), 'personal'),
            (12, 16, 'Армрестлинг', 'Новогодний турнир по армрестлингу', 'univ', gym, (14, 18), 'personal'),
            (12, 23, 'Фитнес', 'Новогодняя зарядка в спортивном зале', 'univ', hall, (12, 14), 'personal'),
            (2, 18, 'Шахматы', 'Командное первенство по шахматам', 'interfac', online, (15, 20), 'personal'),
            (3, 18, 'Настольный теннис', 'Межвузовский турнир по настольному теннису', 'interuniv', hall, (11, 18), 'personal'),
            (4, 22, 'Пауэрлифтинг', 'Финал первенства по жиму лежа', 'univ', gym, (12, 16), 'personal'),
            (5, 13, 'Волейбол', 'Пляжный волейбол: открытие сезона', 'city', stadium, (12, 18), 'team'),
            (5, 20, 'Бадминтон', 'Финал первенства по бадминтону', 'univ', hall, (12, 17), 'personal'),
        ]
        plan.sort(key=lambda r: ((r[0] - 9) % 12, r[1]))  # по порядку учебного года
        # Дополнительно – еженедельные тренировки сборных (брони без мероприятий)
        events = []
        for month, day, sport, title, lvl, venue, (h1, h2), fmt in plan:
            year = 2026 if month >= 9 else 2027
            d = datetime.date(year, month, day)
            start, end = aware(d, h1), aware(d, h2)
            if end.date() < TODAY:
                status = 'finished'
            elif d <= TODAY + datetime.timedelta(days=21):
                status = 'registration'
            elif d <= TODAY + datetime.timedelta(days=75):
                status = 'approved'
            elif d <= TODAY + datetime.timedelta(days=130):
                status = 'review'
            else:
                status = 'draft'
            if title.startswith('Турнир по дартсу'):
                status = 'cancelled'  # отменен из-за ремонта зала (пример отмены)
            max_p = 8 if fmt == 'team' else (40 if 'ГТО' in title or 'кросс' in title.lower()
                                             or 'забег' in title.lower() else 24)
            e = Event.objects.create(
                title=title, sport_type=sports[sport], level=levels[lvl], status=statuses[status],
                venue=venue, organizer=organizer if rnd.random() < 0.75 else org2,
                start_dt=start, end_dt=end, reg_deadline=start - datetime.timedelta(days=3),
                max_participants=max_p, format=fmt,
                description=f'{title}. Вид спорта: {sport}. Участвуют студенты всех факультетов '
                            f'Университета, имеющие медицинский допуск.')
            e.regulations_file.save(f'polozhenie_{len(events) + 1}.docx', ContentFile(docx_bytes(
                f'Положение о проведении: {title}',
                ['1. Общие положения.', '2. Сроки и место проведения.', '3. Участники и порядок допуска.',
                 '4. Программа и правила.', '5. Определение победителей и награждение.'])), save=True)
            VenueBooking.objects.create(venue=venue, event=e, start_dt=start, end_dt=end, booked_by=e.organizer,
                                        purpose=title, status='cancelled' if status == 'cancelled' else 'active')
            EventStaff.objects.create(event=e, user=rnd.choice(judges), staff_role='chief', phone='+7 (495) 500-03-63')
            EventStaff.objects.create(event=e, user=e.organizer, staff_role='resp')
            events.append(e)

        # Тренировки сборных: вторник и четверг 18–20 в спортзале, пн и ср 17–19 в тренажерном
        busy_days = {(e.venue_id, timezone.localtime(e.start_dt).date()) for e in events}
        d = datetime.date(2026, 9, 7)
        while d < datetime.date(2027, 6, 30):
            if (hall.pk, d) in busy_days or (gym.pk, d) in busy_days:
                d += datetime.timedelta(days=1)  # в день соревнования тренировку не ставим
                continue
            if d.weekday() in (1, 3) and not (datetime.date(2026, 12, 28) <= d <= datetime.date(2027, 2, 8)):
                VenueBooking.objects.create(venue=hall, start_dt=aware(d, 18), end_dt=aware(d, 20),
                                            booked_by=organizer, purpose='Тренировка сборных команд')
            if d.weekday() in (0, 2) and not (datetime.date(2026, 12, 28) <= d <= datetime.date(2027, 2, 8)):
                VenueBooking.objects.create(venue=gym, start_dt=aware(d, 17), end_dt=aware(d, 19),
                                            booked_by=org2, purpose='Секция силовой подготовки')
            d += datetime.timedelta(days=1)

        # --- Заявки и результаты ---
        for e in events:
            code = e.status.code
            if code in ('draft', 'review', 'approved'):
                continue
            if e.is_team:
                pool = [tm for tm in teams if tm.sport_type == e.sport_type]
                top = min(e.max_participants, len(pool))
                chosen = rnd.sample(pool, rnd.randint(min(4, top), top))
                apps = []
                for tm in chosen:
                    st = 'accepted' if code != 'registration' or rnd.random() < 0.5 else 'submitted'
                    apps.append(Application.objects.create(
                        event=e, team=tm, submitted_by=tm.captain.user, status=app_st[st], medical_ok=True,
                        reviewed_by=e.organizer if st == 'accepted' else None,
                        reviewed_at=e.reg_deadline if st == 'accepted' else None))
            else:
                n = rnd.randint(int(e.max_participants * 0.5), e.max_participants)
                if code == 'registration':
                    n = rnd.randint(5, int(e.max_participants * 0.6))
                chosen = rnd.sample(students[1:], n)
                apps = []
                for s in chosen:
                    if code == 'registration':
                        st = rnd.choice(['submitted', 'submitted', 'accepted', 'accepted', 'rejected'])
                    else:
                        st = rnd.choice(['accepted'] * 8 + ['rejected', 'withdrawn'])
                    apps.append(Application.objects.create(
                        event=e, student=s, submitted_by=s.user, status=app_st[st],
                        medical_ok=st == 'accepted', reviewed_by=e.organizer if st in ('accepted', 'rejected') else None,
                        reviewed_at=e.reg_deadline if st in ('accepted', 'rejected') else None,
                        comment='Нет медицинского допуска' if st == 'rejected' else ''))
            if code == 'finished':
                accepted = [a for a in apps if a.status.code == 'accepted']
                rnd.shuffle(accepted)
                chief = e.staff.filter(staff_role='chief').first()
                for place, a in enumerate(accepted[:8], 1):
                    score = (f'{rnd.randint(1, 5)}:{rnd.randint(0, 3)}' if e.is_team
                             else f'{rnd.randint(60, 98)} баллов')
                    Result.objects.create(event=e, student=a.student, team=a.team, place=place, score=score,
                                          points=POINTS_BY_PLACE.get(place, 0),
                                          protocol_no=f'П-{e.pk:03d}', judge=chief)
        # Демо-студент: заявки на ближайшие личные мероприятия
        for e in events:
            if e.status.code == 'registration' and not e.is_team and not e.applications.filter(student=me).exists():
                Application.objects.create(event=e, student=me, submitted_by=me.user,
                                           status=app_st['accepted' if 'ГТО' in e.title else 'submitted'])
        past_personal = [e for e in events if e.status.code == 'finished' and not e.is_team][:2]
        for e in past_personal:
            if not e.results.filter(student=me).exists():
                Application.objects.create(event=e, student=me, submitted_by=me.user, status=app_st['accepted'],
                                           medical_ok=True)
                taken = set(e.results.values_list('place', flat=True))
                place = next(p for p in range(2, 20) if p not in taken)
                Result.objects.create(event=e, student=me, place=place, score='88 баллов',
                                      points=POINTS_BY_PLACE.get(place, 0), protocol_no=f'П-{e.pk:03d}')

        # Время подачи заявок: за 4–14 дней до начала мероприятия, но не позже «сегодня»
        limit = aware(TODAY, 9)
        for a in Application.objects.select_related('event'):
            when = a.event.start_dt - datetime.timedelta(days=rnd.randint(4, 14), hours=rnd.randint(0, 9),
                                                         minutes=rnd.randint(0, 59))
            Application.objects.filter(pk=a.pk).update(submitted_at=min(when, limit - datetime.timedelta(
                hours=rnd.randint(1, 60), minutes=rnd.randint(0, 59))) if when > limit else when)

        # --- Новости, документы, обращения, уведомления, журнал ---
        news = [
            ('Сборная ФИТ выиграла кибертурнир Университета', 'kiberturnir-2026', datetime.date(2026, 11, 23)),
            ('Открыта регистрация на Новогодний кубок по мини-футболу', 'novogodniy-kubok', datetime.date(2026, 12, 1)),
            ('Итоги осенней сдачи нормативов ГТО', 'itogi-gto-osen', datetime.date(2026, 9, 25)),
            ('Спартакиада факультетов 2026/27: положение и календарь', 'spartakiada-2026', datetime.date(2026, 9, 5)),
            ('Тренировки сборных команд по вторникам и четвергам', 'trenirovki-sbornyh', datetime.date(2026, 9, 8)),
        ]
        for title, slug, d in news:
            News.objects.create(title=title, slug=slug, published_at=aware(d, 12), author=organizer,
                                text=f'{title}. Подробности – в календаре мероприятий и в разделе «Документы». '
                                     'Вопросы можно задать через форму обратной связи или в кабинете № 217 '
                                     'главного корпуса (Студенческий совет).')
        doc = Document(title='Положение о спартакиаде факультетов 2026/27 учебного года', doc_type='polozhenie',
                       uploaded_by=organizer)
        doc.file.save('spartakiada_2026_27.docx', ContentFile(docx_bytes(
            'Положение о спартакиаде факультетов', ['Виды программы: мини-футбол, волейбол, баскетбол, '
                                                    'настольный теннис, шахматы.', 'Зачет по сумме очков.'])), save=True)
        doc2 = Document(title='Регламент бронирования спортивных площадок', doc_type='reglament',
                        uploaded_by=organizer)
        doc2.file.save('reglament_bronirovaniya.docx', ContentFile(docx_bytes(
            'Регламент бронирования площадок', ['Бронь оформляется в системе не позднее чем за 3 дня.'])), save=True)
        Feedback.objects.create(name='Мария', email='maria@example.invalid', subject='Секция бадминтона',
                                message='Будет ли секция бадминтона во втором семестре? Хотелось бы заниматься по субботам.')
        Feedback.objects.create(name='Тимур', email='timur@example.invalid', subject='Справка для допуска',
                                message='Какую медицинскую справку нужно принести для участия в турнире по армрестлингу?',
                                is_processed=True, answer='Справка о группе здоровья из поликлиники, срок – не старше года.')
        Notification.objects.create(user=me.user, text='Заявка на «Сдача нормативов ГТО: декабрьская сессия» принята.',
                                    link='/cabinet/applications/')
        Notification.objects.create(user=organizer, text='Новые заявки ждут рассмотрения.',
                                    link='/cabinet/org/applications/')
        for e in events[:12]:
            ActionLog.objects.create(user=e.organizer, action=f'Мероприятие создано: {e.title}',
                                     object_type='Мероприятие', object_id=e.pk, ip='10.0.0.15')
        self.stdout.write(self.style.SUCCESS(
            f'Готово: {Event.objects.count()} мероприятий, {VenueBooking.objects.count()} броней, '
            f'{StudentProfile.objects.count()} студентов, {Team.objects.count()} команд, '
            f'{Application.objects.count()} заявок, {Result.objects.count()} результатов.'))
