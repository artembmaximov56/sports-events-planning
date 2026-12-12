"""Автоматические тесты системы: бизнес-правила бронирования и заявок,
права ролей, выгрузки документов, публичные страницы."""
import datetime
import io

from django.contrib.auth import get_user_model
from django.contrib.auth.models import Group
from django.core.exceptions import ValidationError
from django.test import TestCase
from django.utils import timezone
from docx import Document as DocxDocument
from openpyxl import load_workbook

from cabinet.views import submit_application
from core.models import Faculty, StudentProfile, StudyGroup
from events.models import (Application, ApplicationStatus, Event, EventLevel, EventStatus, SportType,
                           Team, TeamMember, Venue, VenueBooking)

User = get_user_model()


def aware(days, hour):
    """Время через days дней от текущего момента, в указанный час."""
    d = timezone.localdate() + datetime.timedelta(days=days)
    return timezone.make_aware(datetime.datetime.combine(d, datetime.time(hour, 0)))


class BaseData(TestCase):
    """Минимальный набор справочников, пользователей и одно мероприятие."""

    @classmethod
    def setUpTestData(cls):
        groups = {n: Group.objects.create(name=n) for n in ('Администратор', 'Организатор', 'Судья', 'Студент')}
        for i, (n, c) in enumerate([('Черновик', 'draft'), ('Утверждено', 'approved'),
                                    ('Регистрация открыта', 'registration'), ('Проводится', 'running'),
                                    ('Завершено', 'finished'), ('Отменено', 'cancelled'), ('На согласовании', 'review')]):
            EventStatus.objects.create(name=n, code=c, sort_order=i)
        for n, c, p in [('Подана', 'submitted', True), ('Принята', 'accepted', True),
                        ('Отклонена', 'rejected', False), ('Отозвана', 'withdrawn', False)]:
            ApplicationStatus.objects.create(name=n, code=c, counts_as_place=p)
        cls.level = EventLevel.objects.create(name='Внутривузовское', code='univ')
        cls.chess = SportType.objects.create(name='Шахматы', category='mind')
        cls.football = SportType.objects.create(name='Мини-футбол', is_team=True)
        cls.hall = Venue.objects.create(name='Спортивный зал', address='ул. Автозаводская, д. 2', capacity=100,
                                        opening_time=datetime.time(8), closing_time=datetime.time(22))
        cls.fac = Faculty.objects.create(name='Факультет информационных технологий', short_name='ФИТ')
        cls.group = StudyGroup.objects.create(code='ФИТ-11-26', faculty=cls.fac)

        def user(name, group):
            u = User.objects.create_user(name, password='pass12345')
            u.groups.add(groups[group])
            return u
        cls.admin = user('admin', 'Администратор')
        cls.org = user('organizer', 'Организатор')
        cls.students = []
        for i in range(3):
            u = user(f'st{i}', 'Студент')
            cls.students.append(StudentProfile.objects.create(
                user=u, last_name=f'Студентов{i}', first_name='Иван', faculty=cls.fac, study_group=cls.group))
        cls.event = Event.objects.create(
            title='Блиц-турнир', sport_type=cls.chess, level=cls.level,
            status=EventStatus.objects.get(code='registration'), venue=cls.hall, organizer=cls.org,
            start_dt=aware(10, 15), end_dt=aware(10, 18), reg_deadline=aware(7, 23), max_participants=2)
        VenueBooking.objects.create(venue=cls.hall, event=cls.event, start_dt=cls.event.start_dt,
                                    end_dt=cls.event.end_dt, booked_by=cls.org, purpose='Блиц-турнир')


class BookingTests(BaseData):
    def test_overlap_is_rejected(self):
        """Бронь, пересекающаяся с действующей, не проходит проверку."""
        b = VenueBooking(venue=self.hall, start_dt=aware(10, 17), end_dt=aware(10, 19), booked_by=self.org)
        with self.assertRaises(ValidationError):
            b.full_clean()

    def test_adjacent_booking_is_allowed(self):
        """Бронь встык (с 18:00 после окончания в 18:00) разрешена."""
        b = VenueBooking(venue=self.hall, start_dt=aware(10, 18), end_dt=aware(10, 20), booked_by=self.org)
        b.full_clean()

    def test_cancelled_booking_does_not_block(self):
        VenueBooking.objects.filter(event=self.event).update(status='cancelled')
        b = VenueBooking(venue=self.hall, start_dt=aware(10, 16), end_dt=aware(10, 17), booked_by=self.org)
        b.full_clean()

    def test_outside_opening_hours(self):
        b = VenueBooking(venue=self.hall, start_dt=aware(12, 21), end_dt=aware(12, 23), booked_by=self.org)
        with self.assertRaisesMessage(ValidationError, 'работает'):
            b.full_clean()

    def test_booking_page_shows_conflict(self):
        self.client.login(username='organizer', password='pass12345')
        r = self.client.post('/cabinet/org/bookings/', {
            'venue': self.hall.pk, 'start_dt': timezone.localtime(aware(10, 16)).strftime('%Y-%m-%dT%H:%M'),
            'end_dt': timezone.localtime(aware(10, 17)).strftime('%Y-%m-%dT%H:%M'), 'purpose': 'Тренировка'})
        self.assertContains(r, 'Площадка уже занята')
        self.assertEqual(VenueBooking.objects.count(), 1)


class ApplicationTests(BaseData):
    def test_submit_and_duplicate(self):
        st = self.students[0]
        submit_application(self.event, st, st.user)
        with self.assertRaisesMessage(ValidationError, 'уже подали'):
            submit_application(self.event, st, st.user)

    def test_limit_of_places(self):
        """Третья заявка при двух местах не принимается."""
        for st in self.students[:2]:
            submit_application(self.event, st, st.user)
        with self.assertRaisesMessage(ValidationError, 'Свободных мест нет'):
            submit_application(self.event, self.students[2], self.students[2].user)

    def test_deadline(self):
        self.event.reg_deadline = aware(-1, 10)
        self.event.save()
        with self.assertRaisesMessage(ValidationError, 'закончился'):
            submit_application(self.event, self.students[0], self.students[0].user)

    def test_registration_must_be_open(self):
        self.event.status = EventStatus.objects.get(code='approved')
        self.event.save()
        with self.assertRaisesMessage(ValidationError, 'не открыта'):
            submit_application(self.event, self.students[0], self.students[0].user)

    def test_team_application_only_by_captain(self):
        cap, player = self.students[0], self.students[1]
        team = Team.objects.create(name='ФИТ – мини-футбол', sport_type=self.football, faculty=self.fac, captain=cap)
        TeamMember.objects.create(team=team, student=cap, role='captain')
        TeamMember.objects.create(team=team, student=player)
        ev = Event.objects.create(title='Кубок', sport_type=self.football, level=self.level, format='team',
                                  status=EventStatus.objects.get(code='registration'), venue=self.hall,
                                  organizer=self.org, start_dt=aware(20, 12), end_dt=aware(20, 18),
                                  reg_deadline=aware(15, 23), max_participants=8)
        with self.assertRaisesMessage(ValidationError, 'капитан'):
            submit_application(ev, player, player.user)
        app = submit_application(ev, cap, cap.user)
        self.assertEqual(app.team, team)

    def test_accept_creates_notification(self):
        st = self.students[0]
        app = submit_application(self.event, st, st.user)
        self.client.login(username='organizer', password='pass12345')
        self.client.post('/cabinet/org/applications/', {'app': app.pk, 'decision': 'accepted', 'medical_ok': 'on'})
        app.refresh_from_db()
        self.assertEqual(app.status.code, 'accepted')
        self.assertTrue(st.user.notifications.filter(text__contains='принята').exists())


class RoleTests(BaseData):
    def test_guest_redirected_to_login(self):
        r = self.client.get('/cabinet/')
        self.assertEqual(r.status_code, 302)
        self.assertIn('/login/', r['Location'])

    def test_student_has_no_organizer_access(self):
        self.client.login(username='st0', password='pass12345')
        self.assertEqual(self.client.get('/cabinet/org/events/').status_code, 403)
        self.assertEqual(self.client.get('/panel/').status_code, 403)

    def test_organizer_has_no_admin_panel(self):
        self.client.login(username='organizer', password='pass12345')
        self.assertEqual(self.client.get('/cabinet/org/events/').status_code, 200)
        self.assertEqual(self.client.get('/panel/').status_code, 403)

    def test_admin_sees_everything(self):
        self.client.login(username='admin', password='pass12345')
        for url in ('/panel/', '/panel/users/', '/panel/dictionaries/', '/panel/feedback/', '/panel/log/',
                    '/panel/settings/', '/cabinet/org/events/'):
            self.assertEqual(self.client.get(url).status_code, 200, url)


class ExportTests(BaseData):
    def setUp(self):
        self.client.login(username='organizer', password='pass12345')

    def test_plan_xlsx(self):
        month = timezone.localtime(self.event.start_dt).strftime('%Y-%m')
        r = self.client.get(f'/cabinet/org/exports/?month={month}&fmt=xlsx')
        wb = load_workbook(io.BytesIO(r.content))
        values = [c.value for row in wb.active.iter_rows() for c in row]
        self.assertIn('Блиц-турнир', values)

    def test_plan_docx(self):
        month = timezone.localtime(self.event.start_dt).strftime('%Y-%m')
        r = self.client.get(f'/cabinet/org/exports/?month={month}&fmt=docx')
        doc = DocxDocument(io.BytesIO(r.content))
        self.assertIn('Блиц-турнир', doc.tables[0].cell(1, 2).text)

    def test_participants_xlsx(self):
        submit_application(self.event, self.students[0], self.students[0].user)
        r = self.client.get(f'/cabinet/org/events/{self.event.pk}/participants.xlsx')
        wb = load_workbook(io.BytesIO(r.content))
        self.assertEqual(wb.active['B4'].value, 'Студентов0 И.')


class PublicPagesTests(BaseData):
    PAGES = ['/', '/calendar/', '/events/', '/sports/', '/venues/', '/results/', '/rating/', '/news/',
             '/documents/', '/help/', '/contacts/', '/login/']

    def test_pages_ok_with_crumbs_and_author(self):
        for url in self.PAGES + [f'/events/{self.event.pk}/', f'/venues/{self.hall.pk}/']:
            r = self.client.get(url)
            self.assertEqual(r.status_code, 200, url)
            self.assertContains(r, 'class="crumbs"')
            self.assertContains(r, 'Разработчик:')

    def test_menu_has_ten_items(self):
        r = self.client.get('/')
        self.assertGreaterEqual(r.content.decode().count('<li><a href='), 10)

    def test_calendar_feed(self):
        r = self.client.get('/calendar/feed/')
        self.assertEqual(r.json()[0]['title'].strip(), 'Блиц-турнир')

    def test_calendar_feed_period_without_timezone(self):
        import warnings
        with warnings.catch_warnings():
            warnings.simplefilter('error', RuntimeWarning)
            r = self.client.get('/calendar/feed/?start=2000-01-01&end=2100-01-01')
        self.assertEqual(r.status_code, 200)
        self.assertTrue(r.json())

    def test_feedback_form(self):
        r = self.client.post('/contacts/', {'name': 'Анна', 'email': 'a@example.com', 'subject': 'Вопрос',
                                            'message': 'Когда начнется турнир по шахматам?'}, follow=True)
        self.assertContains(r, 'Обращение отправлено')


class ProfileTests(BaseData):
    def test_faculty_must_match_group(self):
        """Профиль с группой чужого факультета не проходит проверку."""
        other = Faculty.objects.create(name='Юридический факультет', short_name='ЮФ')
        p = self.students[0]
        p.faculty = other
        with self.assertRaises(ValidationError):
            p.full_clean()
        p.faculty = self.fac
        p.full_clean()          # с факультетом своей группы ошибки нет

