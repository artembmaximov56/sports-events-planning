"""Регистрация моделей в стандартной админке Django (резервный инструмент ДИТ)."""
from django.contrib import admin

from .models import ActionLog, Document, Faculty, Feedback, News, Notification, StudentProfile, StudyGroup

for m in (Faculty, StudyGroup, News, Document, Feedback, Notification):
    admin.site.register(m)


@admin.register(StudentProfile)
class StudentAdmin(admin.ModelAdmin):
    list_display = ('last_name', 'first_name', 'faculty', 'study_group', 'course')
    list_filter = ('faculty', 'course')
    search_fields = ('last_name', 'first_name')


@admin.register(ActionLog)
class ActionLogAdmin(admin.ModelAdmin):
    list_display = ('created_at', 'user', 'action', 'object_type', 'object_id')
    list_filter = ('object_type',)
