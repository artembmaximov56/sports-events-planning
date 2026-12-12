"""Панель администратора: дашборд, пользователи и роли, справочники,
обращения, журнал действий, настройки и резервная копия базы."""
import datetime
import json

from django.conf import settings
from django.contrib import messages
from django.contrib.auth import get_user_model
from django.contrib.auth.models import Group
from django.db.models import Count, Q
from django.db.models.functions import ExtractHour, ExtractWeekDay, TruncMonth
from django.http import FileResponse, Http404
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone

from core.context import user_role
from core.models import ActionLog, Faculty, Feedback, StudentProfile
from core.utils import log_action, now, role_required
from events.models import (Application, Event, EventLevel, EventStatus, SportType, Venue,
                           VenueBooking)
from events.views import faculty_rating
from .forms import FeedbackAnswerForm, SportTypeForm, UserRoleForm, VenueForm

User = get_user_model()
WEEKDAYS = ['Пн', 'Вт', 'Ср', 'Чт', 'Пт', 'Сб', 'Вс']
MONTHS = ['Янв', 'Фев', 'Мар', 'Апр', 'Май', 'Июн', 'Июл', 'Авг', 'Сен', 'Окт', 'Ноя', 'Дек']


def dashboard_data():
    """Показатели дашборда за 2026/27 учебный год (сентябрь – июнь)."""
    tz = timezone.get_current_timezone()
    year_start = timezone.make_aware(datetime.datetime(2026, 9, 1), tz)
    year_end = timezone.make_aware(datetime.datetime(2027, 7, 1), tz)
    events = Event.objects.filter(start_dt__gte=year_start, start_dt__lt=year_end)
    today = now()

    # Мероприятия по месяцам: проведено, запланировано, отменено
    by_month = {}
    for row in events.annotate(m=TruncMonth('start_dt')).values('m', 'status__code').annotate(n=Count('id')):
        key = timezone.localtime(row['m']).strftime('%Y-%m') if timezone.is_aware(row['m']) else row['m'].strftime('%Y-%m')
        by_month.setdefault(key, {'done': 0, 'plan': 0, 'cancel': 0})
        code = row['status__code']
        bucket = 'done' if code == 'finished' else 'cancel' if code == 'cancelled' else 'plan'
        by_month[key][bucket] += row['n']
    months = []
    d = datetime.date(2026, 9, 1)
    while d < datetime.date(2027, 7, 1):
        months.append(d.strftime('%Y-%m'))
        d = datetime.date(d.year + d.month // 12, d.month % 12 + 1, 1)
    month_chart = {
        'labels': [MONTHS[int(m[5:]) - 1] + ' ' + m[2:4] for m in months],
        'done': [by_month.get(m, {}).get('done', 0) for m in months],
        'plan': [by_month.get(m, {}).get('plan', 0) for m in months],
        'cancel': [by_month.get(m, {}).get('cancel', 0) for m in months],
    }

    # Участники (принятые заявки) по факультетам
    fac_rows = []
    for fac in Faculty.objects.filter(is_active=True):
        n = Application.objects.filter(status__code='accepted').filter(
            Q(student__faculty=fac) | Q(team__faculty=fac)).count()
        fac_rows.append((fac.short_name, n))

    # Загрузка площадок Университета: часы брони по дням недели
    load = {v.name: [0] * 7 for v in Venue.objects.filter(is_external=False, is_active=True)}
    for b in VenueBooking.objects.filter(status='active', venue__is_external=False,
                                         start_dt__gte=year_start, start_dt__lt=year_end).select_related('venue'):
        hours = (b.end_dt - b.start_dt).total_seconds() / 3600
        load[b.venue.name][timezone.localtime(b.start_dt).weekday()] += round(hours, 1)

    # Заявки по статусам
    app_status = list(Application.objects.values('status__name', 'status__color')
                      .annotate(n=Count('id')).order_by('status__sort_order'))

    kpi = {
        'planned': events.filter(start_dt__gte=today).exclude(status__code='cancelled').count(),
        'finished': events.filter(status__code='finished').count(),
        'participants': StudentProfile.objects.filter(
            Q(applications__status__code='accepted') |
            Q(team_memberships__team__applications__status__code='accepted')).distinct().count(),
        'new_apps': Application.objects.filter(status__code='submitted').count(),
        'cancel_share': round(100 * events.filter(status__code='cancelled').count() / max(events.count(), 1), 1),
        'feedback': Feedback.objects.filter(is_processed=False).count(),
    }
    upcoming = (Event.objects.filter(start_dt__gte=today).exclude(status__code__in=['cancelled', 'draft'])
                .select_related('venue', 'status')[:7])
    return {
        'kpi': kpi, 'upcoming': upcoming, 'rating': faculty_rating()[:6],
        'charts': json.dumps({
            'month': month_chart,
            'faculty': {'labels': [r[0] for r in fac_rows], 'values': [r[1] for r in fac_rows]},
            'load': {'labels': WEEKDAYS, 'series': [{'name': k, 'values': v} for k, v in load.items()]},
            'apps': {'labels': [r['status__name'] for r in app_status],
                     'values': [r['n'] for r in app_status],
                     'colors': [r['status__color'] for r in app_status]},
        }, ensure_ascii=False),
    }


@role_required('admin')
def dashboard(request):
    return render(request, 'panel/dashboard.html', dashboard_data())


@role_required('admin')
def users(request):
    """Пользователи и роли: поиск, смена роли, блокировка."""
    q = request.GET.get('q', '')
    qs = User.objects.prefetch_related('groups').order_by('last_name', 'username')
    if q:
        qs = qs.filter(Q(username__icontains=q) | Q(last_name__icontains=q) | Q(first_name__icontains=q))
    if request.method == 'POST':
        user = get_object_or_404(User, pk=request.POST['user'])
        form = UserRoleForm(request.POST)
        if form.is_valid() and user != request.user:
            user.groups.clear()
            user.groups.add(Group.objects.get(name=form.cleaned_data['role']))
            user.is_active = form.cleaned_data['is_active']
            user.save()
            log_action(request, f'Изменена роль пользователя {user.username}: {form.cleaned_data["role"]}')
            messages.success(request, f'Пользователь {user.username} обновлен.')
        else:
            messages.error(request, 'Нельзя изменить собственную роль.')
        return redirect(request.get_full_path())
    rows = [(u, user_role(u)) for u in qs[:60]]
    return render(request, 'panel/users.html', {'rows': rows, 'q': q, 'total': qs.count(),
                                                'roles': UserRoleForm.ROLES})


@role_required('admin')
def dictionaries(request):
    """Справочники: виды спорта, площадки, уровни и статусы мероприятий."""
    sport_form, venue_form = SportTypeForm(prefix='s'), VenueForm(prefix='v')
    if request.method == 'POST':
        if request.POST.get('kind') == 'sport':
            sport_form = SportTypeForm(request.POST, prefix='s')
            if sport_form.is_valid():
                obj = sport_form.save()
                log_action(request, f'Добавлен вид спорта «{obj}»', obj)
                messages.success(request, 'Вид спорта добавлен.')
                return redirect('panel:dictionaries')
        else:
            venue_form = VenueForm(request.POST, request.FILES, prefix='v')
            if venue_form.is_valid():
                obj = venue_form.save()
                log_action(request, f'Добавлена площадка «{obj}»', obj)
                messages.success(request, 'Площадка добавлена.')
                return redirect('panel:dictionaries')
    return render(request, 'panel/dictionaries.html', {
        'sports': SportType.objects.annotate(n=Count('events')), 'venues': Venue.objects.all(),
        'levels': EventLevel.objects.all(), 'statuses': EventStatus.objects.all(),
        'faculties': Faculty.objects.annotate(n=Count('students')),
        'sport_form': sport_form, 'venue_form': venue_form})


@role_required('admin')
def feedback(request):
    """Обращения из формы обратной связи и ответы на них."""
    if request.method == 'POST':
        fb = get_object_or_404(Feedback, pk=request.POST['fb'])
        form = FeedbackAnswerForm(request.POST, instance=fb)
        if form.is_valid():
            obj = form.save(commit=False)
            obj.is_processed = True
            obj.save()
            log_action(request, f'Обработано обращение «{fb.subject}»', fb)
            messages.success(request, 'Ответ сохранен.')
        return redirect('panel:feedback')
    return render(request, 'panel/feedback.html', {'items': Feedback.objects.all()[:50]})


@role_required('admin')
def log(request):
    """Журнал действий пользователей с фильтром по пользователю."""
    qs = ActionLog.objects.select_related('user')
    who = request.GET.get('user', '')
    if who:
        qs = qs.filter(user__username=who)
    return render(request, 'panel/log.html', {'items': qs[:100], 'who': who})


SETTINGS_SECTIONS = [
    ('general', 'Общие сведения'),
    ('venues', 'Площадки'),
    ('sports', 'Виды спорта'),
    ('notifications', 'Уведомления'),
    ('backup', 'Резервная копия базы'),
    ('about', 'О системе'),
]


@role_required('admin')
def settings_page(request, section='general'):
    """Настройки: шесть разделов меню; раздел «Резервная копия» отдает файл базы."""
    if section not in dict(SETTINGS_SECTIONS):
        raise Http404
    db_path = settings.DATABASES['default']['NAME']
    info = {
        'db_size': round(db_path.stat().st_size / 1024, 1) if hasattr(db_path, 'stat') and db_path.exists() else 0,
        'users': User.objects.count(), 'events': Event.objects.count(),
        'venues': Venue.objects.count(), 'sports': SportType.objects.count(),
        'notify_users': User.objects.filter(notifications__isnull=False).distinct().count(),
    }
    return render(request, 'panel/settings.html', {
        'sections': SETTINGS_SECTIONS, 'section': section, 'section_name': dict(SETTINGS_SECTIONS)[section],
        'info': info, 'venues': Venue.objects.all(), 'sports': SportType.objects.all()})


@role_required('admin')
def backup(request):
    """Скачивание копии файла базы данных SQLite."""
    db_path = settings.DATABASES['default']['NAME']
    log_action(request, 'Скачана резервная копия базы данных')
    stamp = timezone.localtime().strftime('%Y%m%d_%H%M')
    return FileResponse(open(db_path, 'rb'), as_attachment=True, filename=f'sportplan_{stamp}.sqlite3')
