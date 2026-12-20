from django.urls import path

from . import views

urlpatterns = [
    path("mirror/", views.hand_mirror, name="hand_mirror"),
    path("hardware/", views.hardware_console, name="hardware_console"),
]
