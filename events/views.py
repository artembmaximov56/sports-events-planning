"""Публичные страницы планирования: календарь, мероприятия, виды спорта,
площадки, результаты и рейтинг факультетов."""
import datetime

from django.db.models import Count, Q, Sum
from django.http import JsonResponse
from django.shortcuts import get_object_or_404, render
from django.utils import timezone
from django.utils.dateparse import parse_datetime, parse_date

from core.models import Faculty
from core.utils import now
from .models import Event, EventLevel, Result, SportType, Venue, VenueBooking

# Мероприятия, которые видят все посетители (черновики и согласование скрыты)
PUBLIC_STATUSES = ['approved', 'registration', 'running', 'finished', 'cancelled']


def public_events():
    return (Event.objects.filter(status__code__in=PUBLIC_STATUSES)
            .select_related('sport_type', 'venue', 'status', 'level'))


def calendar(request):
    """Страница календаря (данные подгружает FullCalendar из events_feed)."""
    return render(request, 'events/calendar.html', {
        'sports': SportType.objects.all(), 'venues': Venue.objects.filter(is_active=True),
        'demo_date': now().date().isoformat()})


def events_feed(request):
    """Мероприятия в формате JSON для календаря за видимый период."""
    qs = public_events()
    start = parse_datetime(request.GET.get('start', '') or '')
    end = parse_datetime(request.GET.get('end', '') or '')
    if start and end:
        # Календарь может прислать время без пояса: считаем его московским
        if timezone.is_naive(start):
            start = timezone.make_aware(start)
        if timezone.is_naive(end):
            end = timezone.make_aware(end)
        qs = qs.filter(start_dt__lt=end, end_dt__gt=start)
    if request.GET.get('sport'):
        qs = qs.filter(sport_type_id=request.GET['sport'])
    if request.GET.get('venue'):
        qs = qs.filter(venue_id=request.GET['venue'])
    data = [{
        'id': e.pk,
        'title': f'{e.sport_type.icon} {e.title}'.strip(),
        # Время без часового пояса: календарь показывает московское время как есть
        'start': timezone.localtime(e.start_dt).strftime('%Y-%m-%dT%H:%M:%S'),
        'end': timezone.localtime(e.end_dt).strftime('%Y-%m-%dT%H:%M:%S'),
        'url': f'/events/{e.pk}/',
        'color': e.status.color,
        'extendedProps': {'venue': e.venue.name, 'status': e.status.name},
    } for e in qs]
    return JsonResponse(data, safe=False)


def event_list(request):
    """Список мероприятий с фильтрами по виду спорта, уровню, площадке и периоду."""
    qs = public_events()
    f = {k: request.GET.get(k, '') for k in ('sport', 'level', 'venue', 'period', 'q')}
    if f['sport']:
        qs = qs.filter(sport_type_id=f['sport'])
    if f['level']:
        qs = qs.filter(level_id=f['level'])
    if f['venue']:
        qs = qs.filter(venue_id=f['venue'])
    if f['q']:
        qs = qs.filter(Q(title__icontains=f['q']) | Q(description__icontains=f['q']))
    today = now()
    if f['period'] == 'future':
        qs = qs.filter(start_dt__gte=today)
    elif f['period'] == 'past':
        qs = qs.filter(end_dt__lt=today).order_by('-start_dt')
    return render(request, 'events/list.html', {
        'events': qs, 'f': f, 'sports': SportType.objects.all(),
        'levels': EventLevel.objects.all(), 'venues': Venue.objects.filter(is_active=True)})


def event_detail(request, pk):
    """Карточка мероприятия: сроки, площадка, места, судьи, документы, результаты."""
    event = get_object_or_404(public_events().prefetch_related('staff__user', 'documents'), pk=pk)
    results = event.results.select_related('student__faculty', 'team__faculty')
    accepted = event.applications.filter(status__code='accepted').select_related(
        'student__faculty', 'team__faculty')
    today = now()
    can_apply = (event.status.code == 'registration' and event.reg_deadline >= today
                 and event.free_places() > 0)
    return render(request, 'events/detail.html', {
        'event': event, 'results': results, 'accepted': accepted, 'can_apply': can_apply,
        'free_places': event.free_places()})


def sports(request):
    """Виды спорта с числом мероприятий в учебном году."""
    items = SportType.objects.annotate(
        n=Count('events', filter=~Q(events__status__code__in=['draft', 'cancelled'])))
    return render(request, 'events/sports.html', {'items': items})


def venues(request):
    items = Venue.objects.filter(is_active=True).annotate(n=Count('events'))
    return render(request, 'events/venues.html', {'items': items})


def week_grid(venue, monday):
    """Сетка занятости площадки на неделю: строки – часы, столбцы – дни."""
    tz = timezone.get_current_timezone()
    start = timezone.make_aware(datetime.datetime.combine(monday, datetime.time(0, 0)), tz)
    end = start + datetime.timedelta(days=7)
    bookings = list(VenueBooking.objects.filter(
        venue=venue, status='active', start_dt__lt=end, end_dt__gt=start).select_related('event'))
    hours = range(venue.opening_time.hour, max(venue.closing_time.hour, venue.opening_time.hour + 1))
    days = [monday + datetime.timedelta(days=i) for i in range(7)]
    rows = []
    for h in hours:
        cells = []
        for d in days:
            cell_start = timezone.make_aware(datetime.datetime.combine(d, datetime.time(h, 0)), tz)
            cell_end = cell_start + datetime.timedelta(hours=1)
            busy = next((b for b in bookings if b.start_dt < cell_end and b.end_dt > cell_start), None)
            cells.append(busy)
        rows.append((f'{h:02d}:00', cells))
    return days, rows, len(bookings)


def venue_detail(request, pk):
    """Площадка и ее занятость на выбранную неделю."""
    venue = get_object_or_404(Venue, pk=pk)
    day = parse_date(request.GET.get('week', '') or '') or now().date()
    monday = day - datetime.timedelta(days=day.weekday())
    days, rows, n = week_grid(venue, monday)
    return render(request, 'events/venue_detail.html', {
        'venue': venue, 'days': days, 'rows': rows, 'n_bookings': n, 'monday': monday,
        'prev_week': monday - datetime.timedelta(days=7), 'next_week': monday + datetime.timedelta(days=7),
        'upcoming': venue.events.filter(start_dt__gte=now(), status__code__in=PUBLIC_STATUSES)[:8]})


def results(request):
    """Завершенные мероприятия с призерами."""
    events = (public_events().filter(status__code='finished', results__isnull=False).distinct()
              .order_by('-start_dt').prefetch_related('results__student', 'results__team'))
    sport = request.GET.get('sport', '')
    if sport:
        events = events.filter(sport_type_id=sport)
    return render(request, 'events/results.html', {
        'events': events, 'sports': SportType.objects.all(), 'sport': sport})


def faculty_rating():
    """Зачет факультетов: сумма очков по результатам (личным и командным)."""
    rows = []
    for fac in Faculty.objects.filter(is_active=True):
        personal = Result.objects.filter(student__faculty=fac).aggregate(s=Sum('points'))['s'] or 0
        team = Result.objects.filter(team__faculty=fac).aggregate(s=Sum('points'))['s'] or 0
        medals = Result.objects.filter(Q(student__faculty=fac) | Q(team__faculty=fac), place__lte=3)
        rows.append({'faculty': fac, 'points': personal + team,
                     'gold': medals.filter(place=1).count(), 'silver': medals.filter(place=2).count(),
                     'bronze': medals.filter(place=3).count()})
    rows.sort(key=lambda r: (-r['points'], -r['gold']))
    for i, r in enumerate(rows, 1):
        r['rank'] = i
    return rows


def rating(request):
    return render(request, 'events/rating.html', {'rows': faculty_rating()})
