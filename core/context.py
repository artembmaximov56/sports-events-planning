"""Общие данные для всех шаблонов: название системы, ФИО автора, меню."""
from django.conf import settings


# Главное меню (не менее 10 пунктов): название и имя маршрута
MAIN_MENU = [
    ('Главная', 'core:home'),
    ('Календарь', 'events:calendar'),
    ('Мероприятия', 'events:list'),
    ('Виды спорта', 'events:sports'),
    ('Площадки', 'events:venues'),
    ('Результаты', 'events:results'),
    ('Рейтинг факультетов', 'events:rating'),
    ('Новости', 'core:news'),
    ('Документы', 'core:documents'),
    ('Справка', 'core:help'),
    ('Контакты', 'core:contacts'),
]


def user_role(user):
    """Роль пользователя по группе: admin, organizer, student или guest."""
    if not user.is_authenticated:
        return 'guest'
    if user.is_superuser or user.groups.filter(name='Администратор').exists():
        return 'admin'
    if user.groups.filter(name='Организатор').exists():
        return 'organizer'
    return 'student'


def site_context(request):
    role = user_role(request.user)
    unread = 0
    if request.user.is_authenticated:
        unread = request.user.notifications.filter(is_read=False).count()
    return {
        'SYSTEM_NAME': settings.SYSTEM_NAME,
        'AUTHOR_FIO': settings.AUTHOR_FIO,
        'main_menu': MAIN_MENU,
        'role': role,
        'unread_count': unread,
    }
