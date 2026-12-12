"""Служебные функции: роли, журнал действий, уведомления, «сегодня»."""
import datetime
from functools import wraps

from django.conf import settings
from django.contrib.auth.views import redirect_to_login
from django.core.exceptions import PermissionDenied
from django.utils import timezone

from .context import user_role
from .models import ActionLog, Notification


def now():
    """Текущее время; для демонстрации можно задать дату в settings.DEMO_TODAY."""
    real = timezone.localtime()
    if settings.DEMO_TODAY:
        d = datetime.date.fromisoformat(settings.DEMO_TODAY)
        return real.replace(year=d.year, month=d.month, day=d.day)
    return real


def role_required(*roles):
    """Декоратор: пускает только пользователей с указанными ролями.
    Администратор допускается везде."""
    def decorator(view):
        @wraps(view)
        def wrapper(request, *args, **kwargs):
            if not request.user.is_authenticated:
                return redirect_to_login(request.get_full_path())
            role = user_role(request.user)
            if role != 'admin' and role not in roles:
                raise PermissionDenied('Недостаточно прав для этой страницы.')
            return view(request, *args, **kwargs)
        return wrapper
    return decorator


def client_ip(request):
    return request.META.get('HTTP_X_FORWARDED_FOR', request.META.get('REMOTE_ADDR', '')).split(',')[0] or None


def log_action(request, action, obj=None):
    """Запись в журнал действий."""
    ActionLog.objects.create(
        user=request.user if request.user.is_authenticated else None,
        action=action[:200],
        object_type=obj._meta.verbose_name if obj is not None else '',
        object_id=getattr(obj, 'pk', None),
        ip=client_ip(request),
    )


def notify(user, text, link=''):
    """Создать уведомление пользователю."""
    Notification.objects.create(user=user, text=text[:300], link=link)
