"""Модели общего назначения: факультеты, группы, студенты, новости,
документы, обратная связь, уведомления и журнал действий."""
from django.conf import settings
from django.db import models


class Faculty(models.Model):
    """Факультет Университета (справочник)."""
    name = models.CharField('Название', max_length=150, unique=True)
    short_name = models.CharField('Сокращение', max_length=20)
    dean_office_phone = models.CharField('Телефон деканата', max_length=30, blank=True)
    is_active = models.BooleanField('Действует', default=True)
    sort_order = models.PositiveSmallIntegerField('Порядок', default=0)

    class Meta:
        verbose_name = 'Факультет'
        verbose_name_plural = 'Факультеты'
        ordering = ['sort_order', 'name']

    def __str__(self):
        return self.name


class StudyGroup(models.Model):
    """Учебная группа студентов."""
    FORMS = [('och', 'Очная'), ('ochzaoch', 'Очно-заочная'), ('zaoch', 'Заочная')]
    code = models.CharField('Шифр группы', max_length=30, unique=True)
    faculty = models.ForeignKey(Faculty, on_delete=models.PROTECT, verbose_name='Факультет',
                                related_name='groups')
    course = models.PositiveSmallIntegerField('Курс', default=1)
    form = models.CharField('Форма обучения', max_length=10, choices=FORMS, default='och')
    is_active = models.BooleanField('Действует', default=True)

    class Meta:
        verbose_name = 'Учебная группа'
        verbose_name_plural = 'Учебные группы'
        ordering = ['faculty', 'course', 'code']

    def __str__(self):
        return self.code


class StudentProfile(models.Model):
    """Профиль студента – участника спортивных мероприятий."""
    user = models.OneToOneField(settings.AUTH_USER_MODEL, on_delete=models.CASCADE,
                                related_name='student', verbose_name='Учетная запись')
    last_name = models.CharField('Фамилия', max_length=60)
    first_name = models.CharField('Имя', max_length=60)
    middle_name = models.CharField('Отчество', max_length=60, blank=True)
    faculty = models.ForeignKey(Faculty, on_delete=models.PROTECT, verbose_name='Факультет',
                                related_name='students')
    study_group = models.ForeignKey(StudyGroup, on_delete=models.SET_NULL, null=True, blank=True,
                                    verbose_name='Группа', related_name='students')
    course = models.PositiveSmallIntegerField('Курс', default=1)
    phone = models.CharField('Телефон', max_length=30, blank=True)
    birth_date = models.DateField('Дата рождения', null=True, blank=True)
    gto_badge = models.BooleanField('Есть знак ГТО', default=False)
    medical_group = models.CharField('Медицинская группа', max_length=30, default='основная')

    class Meta:
        verbose_name = 'Студент'
        verbose_name_plural = 'Студенты'
        ordering = ['last_name', 'first_name']

    def __str__(self):
        return self.short_fio

    def clean(self):
        """Факультет профиля должен совпадать с факультетом учебной группы.

        Поле «Факультет» хранится в профиле намеренно (рейтинг факультетов считается без
        лишнего соединения таблиц), поэтому его согласованность с группой проверяется здесь:
        форма профиля вызывает этот метод при сохранении."""
        from django.core.exceptions import ValidationError
        if self.study_group_id and self.faculty_id and self.study_group.faculty_id != self.faculty_id:
            raise ValidationError({'study_group': 'Группа относится к другому факультету.'})

    @property
    def full_fio(self):
        return ' '.join(x for x in [self.last_name, self.first_name, self.middle_name] if x)

    @property
    def short_fio(self):
        """Фамилия и инициалы: «Иванов И. И.»."""
        ini = ''.join(f' {x[0]}.' for x in [self.first_name, self.middle_name] if x)
        return f'{self.last_name}{ini}'


class News(models.Model):
    """Новость спортивной жизни Университета (публичная страница)."""
    title = models.CharField('Заголовок', max_length=200)
    slug = models.SlugField('Адрес', max_length=200, unique=True)
    text = models.TextField('Текст')
    image = models.ImageField('Изображение', upload_to='news/', blank=True)
    published_at = models.DateTimeField('Дата публикации')
    author = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True,
                               verbose_name='Автор')
    is_published = models.BooleanField('Опубликована', default=True)

    class Meta:
        verbose_name = 'Новость'
        verbose_name_plural = 'Новости'
        ordering = ['-published_at']

    def __str__(self):
        return self.title


class Document(models.Model):
    """Документ: положение о соревновании, регламент, протокол."""
    TYPES = [('polozhenie', 'Положение'), ('reglament', 'Регламент'),
             ('protokol', 'Протокол'), ('plan', 'План'), ('drugoe', 'Другое')]
    title = models.CharField('Название', max_length=200)
    file = models.FileField('Файл', upload_to='documents/')
    doc_type = models.CharField('Вид документа', max_length=20, choices=TYPES, default='polozhenie')
    uploaded_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True,
                                    verbose_name='Загрузил')
    uploaded_at = models.DateTimeField('Загружен', auto_now_add=True)
    event = models.ForeignKey('events.Event', on_delete=models.SET_NULL, null=True, blank=True,
                              verbose_name='Мероприятие', related_name='documents')
    is_public = models.BooleanField('Доступен всем', default=True)

    class Meta:
        verbose_name = 'Документ'
        verbose_name_plural = 'Документы'
        ordering = ['-uploaded_at']

    def __str__(self):
        return self.title


class Feedback(models.Model):
    """Обращение через форму обратной связи."""
    name = models.CharField('Имя', max_length=100)
    email = models.EmailField('Электронная почта')
    subject = models.CharField('Тема', max_length=200)
    message = models.TextField('Сообщение')
    created_at = models.DateTimeField('Получено', auto_now_add=True)
    is_processed = models.BooleanField('Обработано', default=False)
    answer = models.TextField('Ответ', blank=True)

    class Meta:
        verbose_name = 'Обращение'
        verbose_name_plural = 'Обращения'
        ordering = ['is_processed', '-created_at']

    def __str__(self):
        return f'{self.subject} ({self.name})'


class Notification(models.Model):
    """Уведомление пользователю (например, о решении по заявке)."""
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE,
                             related_name='notifications', verbose_name='Пользователь')
    text = models.CharField('Текст', max_length=300)
    link = models.CharField('Ссылка', max_length=200, blank=True)
    created_at = models.DateTimeField('Создано', auto_now_add=True)
    is_read = models.BooleanField('Прочитано', default=False)

    class Meta:
        verbose_name = 'Уведомление'
        verbose_name_plural = 'Уведомления'
        ordering = ['-created_at']

    def __str__(self):
        return self.text


class ActionLog(models.Model):
    """Журнал значимых действий пользователей системы."""
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True,
                             verbose_name='Пользователь')
    action = models.CharField('Действие', max_length=200)
    object_type = models.CharField('Тип объекта', max_length=50, blank=True)
    object_id = models.PositiveIntegerField('Код объекта', null=True, blank=True)
    created_at = models.DateTimeField('Время', auto_now_add=True)
    ip = models.GenericIPAddressField('IP-адрес', null=True, blank=True)

    class Meta:
        verbose_name = 'Запись журнала'
        verbose_name_plural = 'Журнал действий'
        ordering = ['-created_at']

    def __str__(self):
        return f'{self.created_at:%d.%m.%Y %H:%M} {self.action}'
