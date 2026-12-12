from django.urls import path

from . import views

app_name = 'events'
urlpatterns = [
    path('calendar/', views.calendar, name='calendar'),
    path('calendar/feed/', views.events_feed, name='feed'),
    path('events/', views.event_list, name='list'),
    path('events/<int:pk>/', views.event_detail, name='detail'),
    path('sports/', views.sports, name='sports'),
    path('venues/', views.venues, name='venues'),
    path('venues/<int:pk>/', views.venue_detail, name='venue'),
    path('results/', views.results, name='results'),
    path('rating/', views.rating, name='rating'),
]
