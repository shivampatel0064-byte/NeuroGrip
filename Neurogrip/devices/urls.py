from django.urls import path

from . import views

urlpatterns = [
    path("readings/", views.ingest_readings, name="api_readings"),
    path("sessions/<int:pk>/readings/", views.session_readings, name="api_session_readings"),
    path("hardware/status/", views.hardware_status, name="api_hardware_status"),
    path("hardware/servo/", views.servo_command, name="api_servo_command"),
    path("hardware/servos/", views.servo_batch_command, name="api_servo_batch_command"),
    path("hardware/home/", views.hardware_home, name="api_hardware_home"),
    path("hardware/stop/", views.hardware_emergency_stop, name="api_hardware_stop"),
    path("hardware/reset-stop/", views.hardware_reset_stop, name="api_hardware_reset_stop"),
    path("mirror/assist/", views.mirror_assist_command, name="api_mirror_assist"),
    path("mirror/assist-stop/", views.mirror_assist_stop, name="api_mirror_assist_stop"),
    path("sessions/<int:pk>/exercise-step/", views.session_exercise_step, name="api_session_exercise_step"),
    path("sessions/<int:pk>/emergency-stop/", views.session_emergency_stop, name="api_session_emergency_stop"),
    path("assistant/", views.assistant_chat, name="api_assistant_chat"),
]
