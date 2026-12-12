"""Формы личного кабинета студента и кабинета организатора."""
from django import forms
from django.contrib.auth import get_user_model

from core.models import Document, StudentProfile
from events.models import Event, EventStaff, Result, Team, VenueBooking

DT = {'type': 'datetime-local'}


class ProfileForm(forms.ModelForm):
    """Студент правит контактные данные; факультет и группу ведет администратор."""
    class Meta:
        model = StudentProfile
        fields = ['phone', 'birth_date', 'gto_badge']
        widgets = {'birth_date': forms.DateInput(attrs={'type': 'date'}, format='%Y-%m-%d')}


class EventForm(forms.ModelForm):
    """Планирование мероприятия. При сохранении создается бронь площадки."""
    class Meta:
        model = Event
        fields = ['title', 'sport_type', 'level', 'venue', 'format', 'start_dt', 'end_dt',
                  'reg_deadline', 'max_participants', 'description', 'regulations_file']
        widgets = {'start_dt': forms.DateTimeInput(attrs=DT, format='%Y-%m-%dT%H:%M'),
                   'end_dt': forms.DateTimeInput(attrs=DT, format='%Y-%m-%dT%H:%M'),
                   'reg_deadline': forms.DateTimeInput(attrs=DT, format='%Y-%m-%dT%H:%M'),
                   'description': forms.Textarea(attrs={'rows': 4})}

    def clean(self):
        data = super().clean()
        venue, start, end = data.get('venue'), data.get('start_dt'), data.get('end_dt')
        if venue and start and end and end > start:
            # Проверяем площадку той же логикой, что и при бронировании
            booking = VenueBooking(venue=venue, start_dt=start, end_dt=end, status='active')
            if self.instance.pk:
                own = self.instance.bookings.filter(status='active').first()
                if own:
                    booking.pk = own.pk
            booking.clean()
        sport, fmt = data.get('sport_type'), data.get('format')
        if sport and fmt == 'team' and not sport.is_team:
            self.add_error('format', 'Для этого вида спорта предусмотрено только личное первенство.')
        return data


class BookingForm(forms.ModelForm):
    """Отдельная бронь площадки (тренировка сборной, подготовка зала и т. п.)."""
    class Meta:
        model = VenueBooking
        fields = ['venue', 'event', 'start_dt', 'end_dt', 'purpose']
        widgets = {'start_dt': forms.DateTimeInput(attrs=DT, format='%Y-%m-%dT%H:%M'),
                   'end_dt': forms.DateTimeInput(attrs=DT, format='%Y-%m-%dT%H:%M')}

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields['event'].required = False
        self.fields['event'].queryset = Event.objects.exclude(
            status__code__in=['finished', 'cancelled'])


class StaffForm(forms.ModelForm):
    """Назначение судьи или ответственного."""
    class Meta:
        model = EventStaff
        fields = ['user', 'staff_role', 'phone', 'note']

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields['user'].queryset = get_user_model().objects.filter(
            groups__name__in=['Организатор', 'Судья']).distinct()


class ResultForm(forms.ModelForm):
    """Внесение результата участника или команды."""
    class Meta:
        model = Result
        fields = ['student', 'team', 'place', 'score', 'protocol_no', 'judge']

    def __init__(self, event, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.event = event
        accepted = event.applications.filter(status__code='accepted')
        self.fields['student'].queryset = StudentProfile.objects.filter(
            applications__in=accepted).distinct()
        self.fields['team'].queryset = Team.objects.filter(applications__in=accepted).distinct()
        self.fields['judge'].queryset = event.staff.all()
        if event.is_team:
            del self.fields['student']
        else:
            del self.fields['team']

    def clean(self):
        data = super().clean()
        if not data.get('student') and not data.get('team'):
            raise forms.ValidationError('Укажите участника.')
        place = data.get('place')
        if place and self.event.results.filter(place=place).exclude(pk=self.instance.pk).exists():
            self.add_error('place', 'Это место уже присвоено другому участнику.')
        return data


class DocumentForm(forms.ModelForm):
    """Загрузка документа к мероприятию (работа с файловой системой)."""
    class Meta:
        model = Document
        fields = ['title', 'doc_type', 'file', 'is_public']

    def clean_file(self):
        f = self.cleaned_data['file']
        allowed = ('.pdf', '.docx', '.doc', '.xlsx', '.jpg', '.png')
        if not f.name.lower().endswith(allowed):
            raise forms.ValidationError('Допустимы файлы PDF, Word, Excel и изображения.')
        if f.size > 10 * 1024 * 1024:
            raise forms.ValidationError('Файл больше 10 МБ.')
        return f


class ExportForm(forms.Form):
    """Параметры выгрузки плана мероприятий."""
    month = forms.DateField(label='Месяц', widget=forms.DateInput(attrs={'type': 'month'}, format='%Y-%m'),
                            input_formats=['%Y-%m'])
    fmt = forms.ChoiceField(label='Формат', choices=[('xlsx', 'Excel (.xlsx)'), ('docx', 'Word (.docx)')])
