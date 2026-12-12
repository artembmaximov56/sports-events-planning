from django.urls import path

from . import views

app_name = 'core'
urlpatterns = [
    path('', views.home, name='home'),
    path('news/', views.news_list, name='news'),
    path('news/<slug:slug>/', views.news_detail, name='news_detail'),
    path('documents/', views.documents, name='documents'),
    path('help/', views.help_page, name='help'),
    path('contacts/', views.contacts, name='contacts'),
]
