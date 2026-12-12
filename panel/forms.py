"""Формы панели администратора."""
from django import forms

from core.models import Feedback
from events.models import SportType, Venue


class UserRoleForm(forms.Form):
    """Смена роли и блокировка пользователя."""
    ROLES = [('Администратор', 'Администратор'), ('Организатор', 'Организатор'),
             ('Судья', 'Судья'), ('Студент', 'Студент')]
    role = forms.ChoiceField(choices=ROLES)
    is_active = forms.BooleanField(required=False)


class SportTypeForm(forms.ModelForm):
    class Meta:
        model = SportType
        fields = ['name', 'category', 'is_team', 'icon', 'description']
        widgets = {'description': forms.Textarea(attrs={'rows': 2})}


class VenueForm(forms.ModelForm):
    class Meta:
        model = Venue
        fields = ['name', 'address', 'venue_type', 'area_m2', 'capacity', 'opening_time',
                  'closing_time', 'is_external', 'photo']
        widgets = {'opening_time': forms.TimeInput(attrs={'type': 'time'}),
                   'closing_time': forms.TimeInput(attrs={'type': 'time'})}

    def clean(self):
        data = super().clean()
        if data.get('opening_time') and data.get('closing_time') and data['closing_time'] <= data['opening_time']:
            raise forms.ValidationError('Время закрытия должно быть позже открытия.')
        return data


class FeedbackAnswerForm(forms.ModelForm):
    class Meta:
        model = Feedback
        fields = ['answer']
