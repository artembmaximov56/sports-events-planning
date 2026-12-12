"""Регистрация моделей планирования в стандартной админке Django."""
from django.contrib import admin

from . import models as m

for model in (m.SportType, m.EventLevel, m.EventStatus, m.ApplicationStatus, m.Venue, m.Team,
              m.TeamMember, m.EventStaff, m.Result, m.VenueBooking):
    admin.site.register(model)


@admin.register(m.Event)
class EventAdmin(admin.ModelAdmin):
    list_display = ('title', 'sport_type', 'venue', 'start_dt', 'status')
    list_filter = ('status', 'sport_type', 'level', 'venue')
    search_fields = ('title',)


@admin.register(m.Application)
class ApplicationAdmin(admin.ModelAdmin):
    list_display = ('event', 'student', 'team', 'status', 'submitted_at')
    list_filter = ('status',)
