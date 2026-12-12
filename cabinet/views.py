"""Личный кабинет студента и кабинет организатора: заявки, команды,
расписание, результаты, уведомления, планирование мероприятий,
бронирование площадок, рассмотрение заявок, судьи, результаты и выгрузки."""
import datetime

from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.core.exceptions import ValidationError
from django.db import transaction
from django.db.models import Count, Q
from django.http import HttpResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from django.views.decorators.http import require_POST

from core.context import user_role
from core.utils import log_action, notify, now, role_required
from events.models import (POINTS_BY_PLACE, Application, ApplicationStatus, Event, EventStatus,
                           Result, Team, VenueBooking)
from . import exports
from .forms import (BookingForm, DocumentForm, EventForm, ExportForm, ProfileForm, ResultForm,
                    StaffForm)

XLSX = 'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet'
DOCX = 'application/vnd.openxmlformats-officedocument.wordprocessingml.document'

# Допустимые переходы статусов мероприятия
STATUS_FLOW = {
    'draft': ['review', 'cancelled'],
    'review': ['approved', 'draft', 'cancelled'],
    'approved': ['registration', 'cancelled'],
    'registration': ['running', 'cancelled'],
    'running': ['finished'],
    'finished': [],
    'cancelled': [],
}


def file_response(data, filename, content_type):
    resp = HttpResponse(data, content_type=content_type)
    resp['Content-Disposition'] = f'attachment; filename="{filename}"'
    return resp


def student_of(request):
    return getattr(request.user, 'student', None)


# ---------- Кабинет студента ----------

@login_required
def home(request):
    """Профиль пользователя; студент может изменить контактные данные."""
    st = student_of(request)
    form = ProfileForm(request.POST or None, instance=st) if st else None
    if form and request.method == 'POST' and form.is_valid():
        form.save()
        messages.success(request, 'Профиль сохранен.')
        return redirect('cabinet:home')
    summary = {}
    if st:
        summary = {'apps': st.applications.count(),
                   'accepted': st.applications.filter(status__code='accepted').count(),
                   'teams': st.team_memberships.filter(is_active=True).count(),
                   'medals': st.results.filter(place__lte=3).count()}
    return render(request, 'cabinet/home.html', {'st': st, 'form': form, 'summary': summary,
                                                 'role_name': dict(ROLE_NAMES)[user_role(request.user)]})


ROLE_NAMES = [('admin', 'Администратор'), ('organizer', 'Организатор'), ('student', 'Студент'),
              ('guest', 'Гость')]


@login_required
def my_applications(request):
    st = student_of(request)
    apps = Application.objects.none()
    if st:
        apps = Application.objects.filter(Q(student=st) | Q(team__members__student=st)).distinct() \
            .select_related('event__sport_type', 'event__venue', 'status', 'team')
    return render(request, 'cabinet/applications.html', {'apps': apps})


@login_required
@require_POST
def apply(request, event_pk):
    """Подача заявки: личной или командной (командную подает капитан)."""
    event = get_object_or_404(Event, pk=event_pk)
    st = student_of(request)
    if not st:
        messages.error(request, 'Заявку может подать только студент.')
        return redirect('events:detail', event.pk)
    try:
        app = submit_application(event, st, request.user)
    except ValidationError as e:
        messages.error(request, e.messages[0])
        return redirect('events:detail', event.pk)
    log_action(request, f'Подана заявка на «{event.title}»', app)
    notify(event.organizer, f'Новая заявка: {app.participant_name} – «{event.title}»',
           '/cabinet/org/applications/')
    messages.success(request, 'Заявка подана. Решение организатора придет в уведомления.')
    return redirect('cabinet:applications')


def submit_application(event, st, user):
    """Бизнес-правила приема заявки. Возвращает созданную заявку или
    выбрасывает ValidationError с понятным текстом."""
    if event.status.code != 'registration':
        raise ValidationError('Регистрация на это мероприятие не открыта.')
    if event.reg_deadline < now():
        raise ValidationError('Прием заявок закончился.')
    with transaction.atomic():
        if event.free_places() <= 0:
            raise ValidationError('Свободных мест нет.')
        status = ApplicationStatus.objects.get(code='submitted')
        if event.is_team:
            team = Team.objects.filter(captain=st, sport_type=event.sport_type, is_active=True).first()
            if not team:
                raise ValidationError('Командную заявку подает капитан команды по этому виду спорта.')
            if event.applications.filter(team=team).exclude(status__code='withdrawn').exists():
                raise ValidationError('Команда уже подала заявку.')
            return Application.objects.create(event=event, team=team, submitted_by=user, status=status)
        if event.applications.filter(student=st).exclude(status__code='withdrawn').exists():
            raise ValidationError('Вы уже подали заявку на это мероприятие.')
        return Application.objects.create(event=event, student=st, submitted_by=user, status=status)


@login_required
@require_POST
def withdraw(request, pk):
    """Отзыв своей заявки до начала мероприятия."""
    app = get_object_or_404(Application, pk=pk, submitted_by=request.user)
    if app.event.start_dt <= now():
        messages.error(request, 'Мероприятие уже началось, заявку отозвать нельзя.')
    else:
        app.status = ApplicationStatus.objects.get(code='withdrawn')
        app.save()
        log_action(request, 'Заявка отозвана', app)
        messages.success(request, 'Заявка отозвана.')
    return redirect('cabinet:applications')


@login_required
def my_teams(request):
    st = student_of(request)
    teams = Team.objects.filter(members__student=st, members__is_active=True).distinct() \
        .prefetch_related('members__student') if st else []
    return render(request, 'cabinet/teams.html', {'teams': teams, 'st': st})


@login_required
def my_schedule(request):
    """Мое расписание: мероприятия с принятыми заявками на ближайшие 60 дней."""
    st = student_of(request)
    events = []
    if st:
        today = now()
        events = Event.objects.filter(
            Q(applications__student=st) | Q(applications__team__members__student=st),
            applications__status__code='accepted', end_dt__gte=today,
            start_dt__lte=today + datetime.timedelta(days=60)).distinct().select_related('venue', 'sport_type')
    return render(request, 'cabinet/schedule.html', {'events': events})


@login_required
def my_results(request):
    st = student_of(request)
    results = Result.objects.filter(Q(student=st) | Q(team__members__student=st)).distinct() \
        .select_related('event', 'team') if st else []
    return render(request, 'cabinet/results.html', {'results': results})


@login_required
def notifications(request):
    items = request.user.notifications.all()[:50]
    if request.method == 'POST':
        request.user.notifications.filter(is_read=False).update(is_read=True)
        return redirect('cabinet:notifications')
    return render(request, 'cabinet/notifications.html', {'items': items})


# ---------- Кабинет организатора ----------

def org_events_qs(request):
    qs = Event.objects.select_related('sport_type', 'venue', 'status').annotate(
        n_apps=Count('applications', filter=Q(applications__status__code='submitted')))
    if user_role(request.user) != 'admin':
        qs = qs.filter(organizer=request.user)
    return qs


@role_required('organizer')
def org_events(request):
    status = request.GET.get('status', '')
    qs = org_events_qs(request).order_by('-start_dt')
    if status:
        qs = qs.filter(status__code=status)
    return render(request, 'cabinet/org_events.html',
                  {'events': qs, 'statuses': EventStatus.objects.all(), 'status': status})


def sync_booking(event, user):
    """Бронь площадки под мероприятие создается и обновляется вместе с ним."""
    booking = event.bookings.filter(status='active').first() or VenueBooking(event=event, booked_by=user)
    booking.venue, booking.start_dt, booking.end_dt = event.venue, event.start_dt, event.end_dt
    booking.purpose = event.title
    if event.status.code == 'cancelled':
        booking.status = 'cancelled'
    booking.full_clean()
    booking.save()


@role_required('organizer')
def org_event_edit(request, pk=None):
    """Создание и редактирование мероприятия с проверкой занятости площадки."""
    event = get_object_or_404(org_events_qs(request), pk=pk) if pk else None
    form = EventForm(request.POST or None, request.FILES or None, instance=event)
    if request.method == 'POST' and form.is_valid():
        with transaction.atomic():
            obj = form.save(commit=False)
            if not pk:
                obj.organizer = request.user
                obj.status = EventStatus.objects.get(code='draft')
            obj.save()
            sync_booking(obj, request.user)
        log_action(request, 'Мероприятие создано' if not pk else 'Мероприятие изменено', obj)
        messages.success(request, 'Мероприятие сохранено, площадка забронирована.')
        return redirect('cabinet:org_event', obj.pk)
    return render(request, 'cabinet/org_event_form.html', {'form': form, 'event': event})


@role_required('organizer')
def org_event(request, pk):
    """Карточка мероприятия для организатора: статусы, судьи, документы, результаты."""
    event = get_object_or_404(org_events_qs(request), pk=pk)
    staff_form = StaffForm(prefix='staff')
    doc_form = DocumentForm(prefix='doc')
    result_form = ResultForm(event, prefix='res')
    if request.method == 'POST':
        action = request.POST.get('action')
        if action == 'status':
            new = EventStatus.objects.get(code=request.POST['code'])
            if new.code in STATUS_FLOW[event.status.code]:
                event.status = new
                event.save()
                if new.code == 'cancelled':
                    event.bookings.update(status='cancelled')
                log_action(request, f'Статус мероприятия: {new.name}', event)
                messages.success(request, f'Статус изменен на «{new.name}».')
            else:
                messages.error(request, 'Такой переход статуса недопустим.')
        elif action == 'staff':
            staff_form = StaffForm(request.POST, prefix='staff')
            if staff_form.is_valid():
                s = staff_form.save(commit=False)
                s.event = event
                s.save()
                notify(s.user, f'Вы назначены: {s.get_staff_role_display()} – «{event.title}»',
                       f'/events/{event.pk}/')
                messages.success(request, 'Назначение сохранено.')
                return redirect('cabinet:org_event', pk)
        elif action == 'doc':
            doc_form = DocumentForm(request.POST, request.FILES, prefix='doc')
            if doc_form.is_valid():
                d = doc_form.save(commit=False)
                d.event, d.uploaded_by = event, request.user
                d.save()
                log_action(request, f'Загружен документ «{d.title}»', d)
                messages.success(request, 'Документ загружен.')
                return redirect('cabinet:org_event', pk)
        elif action == 'result':
            if event.status.code not in ('running', 'finished'):
                messages.error(request, 'Результаты вносятся, когда мероприятие проводится или завершено.')
            else:
                result_form = ResultForm(event, request.POST, prefix='res')
                if result_form.is_valid():
                    r = result_form.save(commit=False)
                    r.event = event
                    r.points = POINTS_BY_PLACE.get(r.place, 0)
                    r.save()
                    log_action(request, f'Внесен результат: {r}', r)
                    messages.success(request, 'Результат внесен.')
                    return redirect('cabinet:org_event', pk)
        if action in ('status',):
            return redirect('cabinet:org_event', pk)
    next_statuses = EventStatus.objects.filter(code__in=STATUS_FLOW[event.status.code])
    return render(request, 'cabinet/org_event.html', {
        'event': event, 'next_statuses': next_statuses, 'staff_form': staff_form,
        'doc_form': doc_form, 'result_form': result_form,
        'apps': event.applications.select_related('status', 'student__faculty', 'team__faculty')})


@role_required('organizer')
def org_bookings(request):
    """Бронирование площадок: список броней и новая бронь с проверкой пересечений."""
    form = BookingForm(request.POST or None)
    if request.method == 'POST' and form.is_valid():
        b = form.save(commit=False)
        b.booked_by = request.user
        try:
            b.full_clean()
        except ValidationError as e:
            form.add_error(None, e.messages[0] if e.messages else 'Ошибка брони')
        else:
            b.save()
            log_action(request, f'Забронирована площадка {b.venue}', b)
            messages.success(request, 'Площадка забронирована.')
            return redirect('cabinet:org_bookings')
    today = now()
    bookings = VenueBooking.objects.filter(end_dt__gte=today - datetime.timedelta(days=1)) \
        .select_related('venue', 'event', 'booked_by').order_by('start_dt')[:40]
    return render(request, 'cabinet/org_bookings.html', {'form': form, 'bookings': bookings})


@role_required('organizer')
@require_POST
def org_booking_cancel(request, pk):
    b = get_object_or_404(VenueBooking, pk=pk)
    b.status = 'cancelled'
    b.save()
    log_action(request, f'Отменена бронь площадки {b.venue}', b)
    messages.success(request, 'Бронь отменена.')
    return redirect('cabinet:org_bookings')


@role_required('organizer')
def org_applications(request):
    """Заявки на рассмотрение по мероприятиям организатора."""
    if request.method == 'POST':
        app = get_object_or_404(Application, pk=request.POST['app'],
                                event__in=org_events_qs(request))
        decision = request.POST.get('decision')
        if decision in ('accepted', 'rejected') and app.status.code == 'submitted':
            if decision == 'accepted' and app.event.applications.filter(
                    status__code='accepted').count() >= app.event.max_participants:
                messages.error(request, 'Все места уже заняты принятыми заявками.')
            else:
                app.status = ApplicationStatus.objects.get(code=decision)
                app.reviewed_by, app.reviewed_at = request.user, timezone.now()
                app.comment = request.POST.get('comment', '')[:300]
                app.medical_ok = bool(request.POST.get('medical_ok'))
                app.save()
                verdict = 'принята' if decision == 'accepted' else 'отклонена'
                notify(app.submitted_by, f'Заявка на «{app.event.title}» {verdict}. {app.comment}'.strip(),
                       '/cabinet/applications/')
                log_action(request, f'Заявка {verdict}', app)
                messages.success(request, f'Заявка {verdict}.')
        return redirect(request.get_full_path())
    show = request.GET.get('show', 'submitted')
    apps = Application.objects.filter(event__in=org_events_qs(request)) \
        .select_related('event', 'status', 'student__faculty', 'student__study_group', 'team__faculty')
    if show != 'all':
        apps = apps.filter(status__code=show)
    return render(request, 'cabinet/org_applications.html', {'apps': apps[:100], 'show': show})


@role_required('organizer')
def org_exports(request):
    """Выгрузки: план на месяц (Excel/Word), протоколы, списки участников."""
    form = ExportForm(request.GET or None, initial={'month': now().date().replace(day=1)})
    if request.GET and form.is_valid():
        month = form.cleaned_data['month']
        start = timezone.make_aware(datetime.datetime(month.year, month.month, 1))
        end = timezone.make_aware(datetime.datetime(month.year + month.month // 12, month.month % 12 + 1, 1))
        events = list(Event.objects.filter(start_dt__gte=start, start_dt__lt=end).exclude(
            status__code__in=['draft', 'cancelled']).select_related(
            'sport_type', 'level', 'venue', 'status', 'organizer').order_by('start_dt'))
        log_action(request, f'Выгружен план на {month:%m.%Y}')
        if form.cleaned_data['fmt'] == 'xlsx':
            return file_response(exports.plan_xlsx(events, month), f'plan_{month:%Y_%m}.xlsx', XLSX)
        return file_response(exports.plan_docx(events, month), f'plan_{month:%Y_%m}.docx', DOCX)
    events = org_events_qs(request).order_by('start_dt')[:30]
    return render(request, 'cabinet/org_exports.html', {'form': form, 'events': events})


def protocol_docx(request, pk):
    """Протокол завершенного мероприятия доступен всем (публичный документ)."""
    event = get_object_or_404(Event, pk=pk, status__code='finished')
    return file_response(exports.protocol_docx(event), f'protocol_{event.pk}.docx', DOCX)


@role_required('organizer')
def participants_xlsx(request, pk):
    event = get_object_or_404(org_events_qs(request), pk=pk)
    return file_response(exports.participants_xlsx(event), f'participants_{event.pk}.xlsx', XLSX)
