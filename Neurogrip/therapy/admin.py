from django.contrib import admin

from .models import Appointment, Exercise, ExercisePlan, HandAssessment, Session, TherapistNote


@admin.register(Exercise)
class ExerciseAdmin(admin.ModelAdmin):
    list_display = ("name", "category", "difficulty", "target_area", "is_active")
    list_filter = ("category", "difficulty", "is_active")


@admin.register(ExercisePlan)
class ExercisePlanAdmin(admin.ModelAdmin):
    list_display = ("patient", "therapist", "start_date", "end_date", "is_active")
    list_filter = ("is_active",)


@admin.register(Session)
class SessionAdmin(admin.ModelAdmin):
    list_display = ("patient", "exercise", "started_at", "completed", "pain_score", "max_angle", "avg_force")
    list_filter = ("completed", "exercise")


@admin.register(Appointment)
class AppointmentAdmin(admin.ModelAdmin):
    list_display = ("patient", "therapist", "scheduled_at", "title", "status")
    list_filter = ("status",)


@admin.register(TherapistNote)
class TherapistNoteAdmin(admin.ModelAdmin):
    list_display = ("patient", "author", "created_at")


@admin.register(HandAssessment)
class HandAssessmentAdmin(admin.ModelAdmin):
    list_display = ("patient", "created_at", "suggested_label", "confidence", "assessed_by")
    list_filter = ("suggested_label",)
