"""Публичные страницы общего назначения: главная, новости, документы,
справка и обратная связь."""
from django.contrib import messages
from django.db.models import Count, Q
from django.shortcuts import get_object_or_404, redirect, render

from events.models import Event, Result, SportType, Venue
from .forms import FeedbackForm
from .models import Document, News, StudentProfile
from .utils import log_action, now


def home(request):
    """Главная: ближайшие мероприятия, новости и сводные цифры."""
    today = now()
    upcoming = (Event.objects.filter(start_dt__gte=today).exclude(status__code__in=['draft', 'cancelled'])
                .select_related('sport_type', 'venue', 'status')[:6])
    stats = {
        'events_year': Event.objects.exclude(status__code='cancelled').count(),
        'sports': SportType.objects.count(),
        'venues': Venue.objects.filter(is_active=True).count(),
        'participants': StudentProfile.objects.filter(
            Q(applications__isnull=False) | Q(team_memberships__isnull=False)).distinct().count(),
    }
    news = News.objects.filter(is_published=True)[:3]
    return render(request, 'core/home.html', {'upcoming': upcoming, 'stats': stats, 'news': news})


def news_list(request):
    items = News.objects.filter(is_published=True)
    return render(request, 'core/news_list.html', {'items': items})


def news_detail(request, slug):
    item = get_object_or_404(News, slug=slug, is_published=True)
    return render(request, 'core/news_detail.html', {'item': item})


def documents(request):
    """Документы: положения о соревнованиях, регламенты, протоколы (скачивание файлов)."""
    doc_type = request.GET.get('type', '')
    docs = Document.objects.filter(is_public=True).select_related('event')
    if doc_type:
        docs = docs.filter(doc_type=doc_type)
    return render(request, 'core/documents.html',
                  {'docs': docs, 'types': Document.TYPES, 'doc_type': doc_type})


def help_page(request):
    """Справка по системе с указанием ФИО автора."""
    return render(request, 'core/help.html')


def contacts(request):
    """Контакты отдела и форма обратной связи."""
    form = FeedbackForm(request.POST or None)
    if request.method == 'POST' and form.is_valid():
        fb = form.save()
        log_action(request, 'Получено обращение через форму обратной связи', fb)
        messages.success(request, 'Спасибо! Обращение отправлено, ответ придет на указанную почту.')
        return redirect('core:contacts')
    return render(request, 'core/contacts.html', {'form': form})
