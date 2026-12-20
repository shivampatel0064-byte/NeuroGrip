from django.urls import path

from . import views

urlpatterns = [
    path("reports/history/", views.report_history, name="report_history"),
    # patient
    path("patient/dashboard/", views.patient_dashboard, name="patient_dashboard"),
    path("patient/exercises/", views.patient_exercises, name="patient_exercises"),
    path("patient/progress/", views.patient_progress, name="patient_progress"),
    path("patient/appointments/", views.patient_appointments, name="patient_appointments"),
    path("patient/start/<int:exercise_id>/", views.start_session, name="start_session"),
    path("patient/session/<int:pk>/", views.session_detail, name="session_detail"),
    path("patient/session/<int:pk>/cancel/", views.session_cancel, name="session_cancel"),
    # therapist
    path("therapist/dashboard/", views.therapist_dashboard, name="therapist_dashboard"),
    path("therapist/patients/", views.therapist_patients, name="therapist_patients"),
    path("therapist/patient/<int:pk>/", views.patient_detail, name="patient_detail"),
    path("therapist/patient/<int:pk>/export.csv", views.export_sessions_csv, name="export_sessions_csv"),
    path("therapist/plans/", views.therapist_plans, name="therapist_plans"),
    path("therapist/exercises/", views.exercise_library, name="exercise_library"),
    path("therapist/exercises/new/", views.exercise_create, name="exercise_create"),
    path("therapist/sessions/", views.therapist_sessions, name="therapist_sessions"),
    path("therapist/reports/", views.therapist_reports, name="therapist_reports"),
]
