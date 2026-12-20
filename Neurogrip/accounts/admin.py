from django.contrib import admin
from django.contrib.auth.admin import UserAdmin

from .models import ActivityLog, PatientProfile, TherapistProfile, User


class PatientInline(admin.StackedInline):
    model = PatientProfile
    fk_name = "user"
    can_delete = False


class TherapistInline(admin.StackedInline):
    model = TherapistProfile
    can_delete = False


@admin.register(User)
class CustomUserAdmin(UserAdmin):
    list_display = ("username", "email", "role", "is_active")
    list_filter = ("role", "is_active")
    fieldsets = UserAdmin.fieldsets + (("Role", {"fields": ("role",)}),)
    add_fieldsets = UserAdmin.add_fieldsets + (("Role", {"fields": ("role",)}),)


@admin.register(PatientProfile)
class PatientProfileAdmin(admin.ModelAdmin):
    list_display = ("user", "affected_hand", "diagnosis", "therapist")
    list_filter = ("therapist", "affected_hand")


@admin.register(TherapistProfile)
class TherapistProfileAdmin(admin.ModelAdmin):
    list_display = ("user", "specialization", "license_number")


@admin.register(ActivityLog)
class ActivityLogAdmin(admin.ModelAdmin):
    list_display = ("created_at", "message", "user")
