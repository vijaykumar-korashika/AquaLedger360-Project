# apps/realtime/urls.py
from django.urls import path

from .views import ticket

urlpatterns = [path("realtime/ticket/", ticket)]