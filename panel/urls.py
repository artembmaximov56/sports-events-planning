from django.urls import path

from . import views

app_name = 'panel'
urlpatterns = [
    path('', views.dashboard, name='dashboard'),
    path('users/', views.users, name='users'),
    path('dictionaries/', views.dictionaries, name='dictionaries'),
    path('feedback/', views.feedback, name='feedback'),
    path('log/', views.log, name='log'),
    path('settings/', views.settings_page, name='settings'),
    path('settings/<slug:section>/', views.settings_page, name='settings_section'),
    path('backup/', views.backup, name='backup'),
]
