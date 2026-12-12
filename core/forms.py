"""Формы общих страниц."""
from django import forms

from .models import Feedback


class FeedbackForm(forms.ModelForm):
    """Форма обратной связи на странице «Контакты»."""
    class Meta:
        model = Feedback
        fields = ['name', 'email', 'subject', 'message']
        widgets = {'message': forms.Textarea(attrs={'rows': 5})}

    def clean_message(self):
        text = self.cleaned_data['message'].strip()
        if len(text) < 10:
            raise forms.ValidationError('Опишите вопрос подробнее (не менее 10 символов).')
        return text
