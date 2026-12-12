"""Модели планирования спортивных мероприятий: справочники, площадки,
мероприятия, бронирования площадок, команды, заявки, судьи и результаты."""
from django.conf import settings
from django.core.exceptions import ValidationError
from django.db import models
from django.db.models import Q

from core.models import Faculty, StudentProfile


class SportType(models.Model):
    """Вид спорта (справочник)."""
    CATEGORIES = [('game', 'Игровые'), ('cycle', 'Циклические'), ('power', 'Силовые'),
                  ('mind', 'Интеллектуальные'), ('gto', 'Комплекс ГТО'), ('cyber', 'Киберспорт'),
                  ('fitness', 'Фитнес')]
    name = models.CharField('Название', max_length=100, unique=True)
    category = models.CharField('Группа видов', max_length=10, choices=CATEGORIES, default='game')
    is_team = models.BooleanField('Командный вид', default=False)
    description = models.TextField('Описание', blank=True)
    icon = models.CharField('Значок', max_length=8, blank=True, help_text='Символ для карточки')

    class Meta:
        verbose_name = 'Вид спорта'
        verbose_name_plural = 'Виды спорта'
        ordering = ['name']

    def __str__(self):
        return self.name


class EventLevel(models.Model):
    """Уровень мероприятия: внутривузовское, межвузовское, городское."""
    name = models.CharField('Название', max_length=60, unique=True)
    code = models.SlugField('Код', max_length=30, unique=True)
    description = models.CharField('Описание', max_length=200, blank=True)
    sort_order = models.PositiveSmallIntegerField('Порядок', default=0)
    is_external = models.BooleanField('Вне Университета', default=False)

    class Meta:
        verbose_name = 'Уровень мероприятия'
        verbose_name_plural = 'Уровни мероприятий'
        ordering = ['sort_order']

    def __str__(self):
        return self.name


class EventStatus(models.Model):
    """Статус мероприятия в процессе планирования."""
    name = models.CharField('Название', max_length=60, unique=True)
    code = models.SlugField('Код', max_length=30, unique=True)
    color = models.CharField('Цвет', max_length=7, default='#888888')
    sort_order = models.PositiveSmallIntegerField('Порядок', default=0)
    is_final = models.BooleanField('Конечный статус', default=False)

    class Meta:
        verbose_name = 'Статус мероприятия'
        verbose_name_plural = 'Статусы мероприятий'
        ordering = ['sort_order']

    def __str__(self):
        return self.name


class ApplicationStatus(models.Model):
    """Статус заявки на участие."""
    name = models.CharField('Название', max_length=40, unique=True)
    code = models.SlugField('Код', max_length=20, unique=True)
    color = models.CharField('Цвет', max_length=7, default='#888888')
    counts_as_place = models.BooleanField('Занимает место', default=True)
    sort_order = models.PositiveSmallIntegerField('Порядок', default=0)

    class Meta:
        verbose_name = 'Статус заявки'
        verbose_name_plural = 'Статусы заявок'
        ordering = ['sort_order']

    def __str__(self):
        return self.name


class Venue(models.Model):
    """Спортивная площадка (зал Университета или внешняя площадка)."""
    TYPES = [('hall', 'Спортивный зал'), ('gym', 'Тренажерный зал'), ('stadium', 'Стадион'),
             ('pool', 'Бассейн'), ('online', 'Онлайн'), ('other', 'Другое')]
    name = models.CharField('Название', max_length=150)
    address = models.CharField('Адрес', max_length=250)
    area_m2 = models.DecimalField('Площадь, кв. м', max_digits=8, decimal_places=1, null=True,
                                  blank=True)
    capacity = models.PositiveIntegerField('Вместимость, чел.', default=30)
    venue_type = models.CharField('Тип', max_length=10, choices=TYPES, default='hall')
    is_external = models.BooleanField('Внешняя площадка', default=False)
    opening_time = models.TimeField('Открытие')
    closing_time = models.TimeField('Закрытие')
    description = models.TextField('Описание', blank=True)
    photo = models.ImageField('Фото', upload_to='venues/', blank=True)
    is_active = models.BooleanField('Используется', default=True)

    class Meta:
        verbose_name = 'Площадка'
        verbose_name_plural = 'Площадки'
        ordering = ['is_external', 'name']

    def __str__(self):
        return self.name


class Event(models.Model):
    """Спортивно-массовое мероприятие."""
    FORMATS = [('personal', 'Личное'), ('team', 'Командное')]
    title = models.CharField('Название', max_length=200)
    sport_type = models.ForeignKey(SportType, on_delete=models.PROTECT, verbose_name='Вид спорта',
                                   related_name='events')
    level = models.ForeignKey(EventLevel, on_delete=models.PROTECT, verbose_name='Уровень',
                              related_name='events')
    status = models.ForeignKey(EventStatus, on_delete=models.PROTECT, verbose_name='Статус',
                               related_name='events')
    venue = models.ForeignKey(Venue, on_delete=models.PROTECT, verbose_name='Площадка',
                              related_name='events')
    organizer = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT,
                                  verbose_name='Организатор', related_name='organized_events')
    start_dt = models.DateTimeField('Начало')
    end_dt = models.DateTimeField('Окончание')
    reg_deadline = models.DateTimeField('Прием заявок до')
    max_participants = models.PositiveIntegerField('Мест (участников или команд)', default=20)
    format = models.CharField('Формат', max_length=10, choices=FORMATS, default='personal')
    description = models.TextField('Описание', blank=True)
    regulations_file = models.FileField('Положение о соревновании', upload_to='regulations/',
                                        blank=True)
    created_at = models.DateTimeField('Создано', auto_now_add=True)
    updated_at = models.DateTimeField('Изменено', auto_now=True)

    class Meta:
        verbose_name = 'Мероприятие'
        verbose_name_plural = 'Мероприятия'
        ordering = ['start_dt']
        # индекс по дате начала: календарь и списки мероприятий выбираются по периоду
        indexes = [models.Index(fields=['start_dt'], name='idx_event_start')]

    def __str__(self):
        return self.title

    def clean(self):
        """Проверка дат: окончание позже начала, прием заявок закрывается до начала."""
        if self.start_dt and self.end_dt and self.end_dt <= self.start_dt:
            raise ValidationError('Окончание мероприятия должно быть позже начала.')
        if self.reg_deadline and self.start_dt and self.reg_deadline > self.start_dt:
            raise ValidationError('Прием заявок должен закончиться до начала мероприятия.')

    @property
    def is_team(self):
        return self.format == 'team'

    def taken_places(self):
        """Сколько мест уже занято заявками (поданные и принятые)."""
        return self.applications.filter(status__counts_as_place=True).count()

    def free_places(self):
        return max(self.max_participants - self.taken_places(), 0)


class VenueBooking(models.Model):
    """Бронирование площадки под мероприятие; пересечения по времени запрещены."""
    STATUSES = [('active', 'Действует'), ('cancelled', 'Отменено')]
    venue = models.ForeignKey(Venue, on_delete=models.CASCADE, verbose_name='Площадка',
                              related_name='bookings')
    event = models.ForeignKey(Event, on_delete=models.CASCADE, null=True, blank=True,
                              verbose_name='Мероприятие', related_name='bookings')
    start_dt = models.DateTimeField('Начало')
    end_dt = models.DateTimeField('Окончание')
    booked_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT,
                                  verbose_name='Забронировал')
    status = models.CharField('Статус', max_length=10, choices=STATUSES, default='active')
    purpose = models.CharField('Назначение', max_length=200, blank=True)
    created_at = models.DateTimeField('Создано', auto_now_add=True)

    class Meta:
        verbose_name = 'Бронирование площадки'
        verbose_name_plural = 'Бронирования площадок'
        ordering = ['start_dt']
        # составной индекс ускоряет проверку пересечения броней по площадке и времени
        indexes = [models.Index(fields=['venue', 'start_dt', 'end_dt'], name='idx_booking_venue_time')]

    def __str__(self):
        from django.utils import timezone
        s, e = timezone.localtime(self.start_dt), timezone.localtime(self.end_dt)
        return f'{self.venue} {s:%d.%m.%Y %H:%M}–{e:%H:%M}'

    def conflicts(self):
        """Действующие брони той же площадки, пересекающиеся по времени."""
        qs = VenueBooking.objects.filter(venue=self.venue, status='active').filter(
            Q(start_dt__lt=self.end_dt) & Q(end_dt__gt=self.start_dt))
        if self.pk:
            qs = qs.exclude(pk=self.pk)
        return qs

    def clean(self):
        """Бизнес-правила бронирования: порядок времени, часы работы, пересечения."""
        if not (self.start_dt and self.end_dt and self.venue_id):
            return
        if self.end_dt <= self.start_dt:
            raise ValidationError('Окончание брони должно быть позже начала.')
        from django.utils import timezone
        start = timezone.localtime(self.start_dt).time()
        end = timezone.localtime(self.end_dt).time()
        if start < self.venue.opening_time or end > self.venue.closing_time:
            raise ValidationError(
                f'Площадка работает с {self.venue.opening_time:%H:%M} до {self.venue.closing_time:%H:%M}.')
        if self.status == 'active':
            other = self.conflicts().first()
            if other:
                raise ValidationError(
                    f'Площадка уже занята: {other.purpose or other.event} '
                    f'({timezone.localtime(other.start_dt):%d.%m.%Y %H:%M}–'
                    f'{timezone.localtime(other.end_dt):%H:%M}).')


class Team(models.Model):
    """Команда студентов (сборная факультета или группы)."""
    name = models.CharField('Название', max_length=100)
    sport_type = models.ForeignKey(SportType, on_delete=models.PROTECT, verbose_name='Вид спорта',
                                   related_name='teams')
    faculty = models.ForeignKey(Faculty, on_delete=models.PROTECT, verbose_name='Факультет',
                                related_name='teams')
    captain = models.ForeignKey(StudentProfile, on_delete=models.PROTECT, verbose_name='Капитан',
                                related_name='captain_of')
    created_at = models.DateTimeField('Создана', auto_now_add=True)
    is_active = models.BooleanField('Действует', default=True)
    logo = models.ImageField('Эмблема', upload_to='teams/', blank=True)
    description = models.TextField('Описание', blank=True)

    class Meta:
        verbose_name = 'Команда'
        verbose_name_plural = 'Команды'
        ordering = ['name']

    def __str__(self):
        return self.name


class TeamMember(models.Model):
    """Состав команды."""
    ROLES = [('captain', 'Капитан'), ('player', 'Игрок'), ('reserve', 'Запасной')]
    team = models.ForeignKey(Team, on_delete=models.CASCADE, verbose_name='Команда',
                             related_name='members')
    student = models.ForeignKey(StudentProfile, on_delete=models.CASCADE, verbose_name='Студент',
                                related_name='team_memberships')
    role = models.CharField('Роль', max_length=10, choices=ROLES, default='player')
    joined_at = models.DateField('В составе с', auto_now_add=True)
    is_active = models.BooleanField('В составе', default=True)

    class Meta:
        verbose_name = 'Участник команды'
        verbose_name_plural = 'Составы команд'
        unique_together = [('team', 'student')]

    def __str__(self):
        return f'{self.student} – {self.team}'


class Application(models.Model):
    """Заявка на участие: личная (студент) или командная (команда)."""
    event = models.ForeignKey(Event, on_delete=models.CASCADE, verbose_name='Мероприятие',
                              related_name='applications')
    student = models.ForeignKey(StudentProfile, on_delete=models.CASCADE, null=True, blank=True,
                                verbose_name='Студент', related_name='applications')
    team = models.ForeignKey(Team, on_delete=models.CASCADE, null=True, blank=True,
                             verbose_name='Команда', related_name='applications')
    submitted_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT,
                                     verbose_name='Подал', related_name='submitted_applications')
    submitted_at = models.DateTimeField('Подана', auto_now_add=True)
    status = models.ForeignKey(ApplicationStatus, on_delete=models.PROTECT, verbose_name='Статус')
    reviewed_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True,
                                    blank=True, verbose_name='Рассмотрел', related_name='+')
    reviewed_at = models.DateTimeField('Рассмотрена', null=True, blank=True)
    comment = models.CharField('Комментарий', max_length=300, blank=True)
    medical_ok = models.BooleanField('Есть медицинский допуск', default=False)

    class Meta:
        verbose_name = 'Заявка'
        verbose_name_plural = 'Заявки'
        ordering = ['-submitted_at']

    def __str__(self):
        return f'{self.participant_name} – {self.event}'

    @property
    def participant_name(self):
        return str(self.team) if self.team_id else str(self.student)

    @property
    def faculty(self):
        return self.team.faculty if self.team_id else self.student.faculty

    @property
    def can_withdraw(self):
        """Отозвать можно поданную или принятую заявку до начала мероприятия."""
        from core.utils import now
        return self.status.code in ('submitted', 'accepted') and self.event.start_dt > now()


class EventStaff(models.Model):
    """Судьи, ответственные и волонтеры мероприятия."""
    ROLES = [('chief', 'Главный судья'), ('judge', 'Судья'), ('resp', 'Ответственный'),
             ('volunteer', 'Волонтер'), ('medic', 'Медицинский работник')]
    event = models.ForeignKey(Event, on_delete=models.CASCADE, verbose_name='Мероприятие',
                              related_name='staff')
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE,
                             verbose_name='Сотрудник', related_name='staff_roles')
    staff_role = models.CharField('Роль', max_length=10, choices=ROLES, default='judge')
    phone = models.CharField('Телефон', max_length=30, blank=True)
    note = models.CharField('Примечание', max_length=200, blank=True)

    class Meta:
        verbose_name = 'Судья или ответственный'
        verbose_name_plural = 'Судьи и ответственные'
        unique_together = [('event', 'user', 'staff_role')]

    def __str__(self):
        return f'{self.get_staff_role_display()}: {self.user.get_full_name() or self.user}'


class Result(models.Model):
    """Результат участника или команды; очки идут в зачет факультета."""
    event = models.ForeignKey(Event, on_delete=models.CASCADE, verbose_name='Мероприятие',
                              related_name='results')
    student = models.ForeignKey(StudentProfile, on_delete=models.CASCADE, null=True, blank=True,
                                verbose_name='Студент', related_name='results')
    team = models.ForeignKey(Team, on_delete=models.CASCADE, null=True, blank=True,
                             verbose_name='Команда', related_name='results')
    place = models.PositiveSmallIntegerField('Место')
    score = models.CharField('Результат (счет, время, баллы)', max_length=50, blank=True)
    points = models.PositiveSmallIntegerField('Очки в зачет факультета', default=0)
    protocol_no = models.CharField('Номер протокола', max_length=30, blank=True)
    judge = models.ForeignKey(EventStaff, on_delete=models.SET_NULL, null=True, blank=True,
                              verbose_name='Судья', related_name='results')
    recorded_at = models.DateTimeField('Внесен', auto_now_add=True)

    class Meta:
        verbose_name = 'Результат'
        verbose_name_plural = 'Результаты'
        ordering = ['event', 'place']

    def __str__(self):
        return f'{self.place} место – {self.participant_name}'

    @property
    def participant_name(self):
        return str(self.team) if self.team_id else str(self.student)

    @property
    def faculty(self):
        return self.team.faculty if self.team_id else self.student.faculty


# Очки за место в зачет факультета (таблица по положению о спартакиаде)
POINTS_BY_PLACE = {1: 10, 2: 8, 3: 6, 4: 5, 5: 4, 6: 3, 7: 2, 8: 1}
