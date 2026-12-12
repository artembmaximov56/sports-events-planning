from django.urls import path

from . import views

app_name = 'cabinet'
urlpatterns = [
    # Кабинет студента
    path('', views.home, name='home'),
    path('applications/', views.my_applications, name='applications'),
    path('applications/<int:pk>/withdraw/', views.withdraw, name='withdraw'),
    path('apply/<int:event_pk>/', views.apply, name='apply'),
    path('teams/', views.my_teams, name='teams'),
    path('schedule/', views.my_schedule, name='schedule'),
    path('results/', views.my_results, name='results'),
    path('notifications/', views.notifications, name='notifications'),
    # Кабинет организатора
    path('org/events/', views.org_events, name='org_events'),
    path('org/events/new/', views.org_event_edit, name='org_event_new'),
    path('org/events/<int:pk>/', views.org_event, name='org_event'),
    path('org/events/<int:pk>/edit/', views.org_event_edit, name='org_event_edit'),
    path('org/events/<int:pk>/participants.xlsx', views.participants_xlsx, name='participants_xlsx'),
    path('org/bookings/', views.org_bookings, name='org_bookings'),
    path('org/bookings/<int:pk>/cancel/', views.org_booking_cancel, name='org_booking_cancel'),
    path('org/applications/', views.org_applications, name='org_applications'),
    path('org/exports/', views.org_exports, name='org_exports'),
    path('protocol/<int:pk>.docx', views.protocol_docx, name='protocol_docx'),
]
