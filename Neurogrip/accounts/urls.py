from django.contrib.auth import views as auth_views
from django.urls import path, reverse_lazy

from . import views

urlpatterns = [
    path("", views.role_redirect, name="home"),
    path("login/", auth_views.LoginView.as_view(redirect_authenticated_user=True), name="login"),
    path("logout/", auth_views.LogoutView.as_view(), name="logout"),
    path("redirect/", views.role_redirect, name="role_redirect"),
    path("profile/", views.profile, name="profile"),
    path(
        "password/",
        auth_views.PasswordChangeView.as_view(
            template_name="registration/password_change.html", success_url=reverse_lazy("profile")
        ),
        name="password_change",
    ),
    # custom admin area
    path("manage/dashboard/", views.admin_dashboard, name="admin_dashboard"),
    path("manage/users/", views.user_list, name="admin_users"),
    path("manage/users/new/", views.user_create, name="admin_user_create"),
    path("manage/users/<int:pk>/toggle/", views.toggle_user, name="admin_user_toggle"),
    path("manage/patients/", views.admin_patients, name="admin_patients"),
    path("manage/patients/<int:pk>/assign/", views.assign_patient, name="admin_assign_patient"),
    path("manage/therapists/", views.admin_therapists, name="admin_therapists"),
    path("manage/devices/", views.device_list, name="admin_devices"),
    path("manage/reports/", views.admin_reports, name="admin_reports"),
    path("manage/settings/", views.admin_settings, name="admin_settings"),
]
