from django.contrib.auth.models import AbstractUser
from django.db import models


class User(AbstractUser):
    class Role(models.TextChoices):
        PATIENT = "patient", "Patient"
        THERAPIST = "therapist", "Therapist/Doctor"
        ADMIN = "admin", "Admin"

    role = models.CharField(max_length=20, choices=Role.choices, default=Role.PATIENT)

    def save(self, *args, **kwargs):
        if self.is_superuser:
            self.role = self.Role.ADMIN
        super().save(*args, **kwargs)

    @property
    def display_name(self):
        return self.get_full_name() or self.username

    @property
    def role_title(self):
        return {"admin": "Administrator", "therapist": "Therapist / Doctor", "patient": "Patient"}.get(self.role, self.role)

    @property
    def access_label(self):
        return {"admin": "Full access", "therapist": "Clinical access", "patient": "Patient access"}.get(self.role, "Limited")

    @property
    def initials(self):
        letters = (self.first_name[:1] + self.last_name[:1]) or self.username[:2]
        return letters.upper()


class TherapistProfile(models.Model):
    user = models.OneToOneField(User, on_delete=models.CASCADE, related_name="therapist_profile")
    specialization = models.CharField(max_length=120, blank=True)
    license_number = models.CharField(max_length=60, blank=True)

    def __str__(self):
        return f"Therapist: {self.user.display_name}"


class PatientProfile(models.Model):
    class Hand(models.TextChoices):
        LEFT = "left", "Left"
        RIGHT = "right", "Right"
        BOTH = "both", "Both"

    user = models.OneToOneField(User, on_delete=models.CASCADE, related_name="patient_profile")
    date_of_birth = models.DateField(null=True, blank=True)
    affected_hand = models.CharField(max_length=10, choices=Hand.choices, default=Hand.RIGHT)
    diagnosis = models.CharField(max_length=200, blank=True, help_text="e.g. stroke, SCI")
    therapist = models.ForeignKey(
        User,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="patients",
        limit_choices_to={"role": User.Role.THERAPIST},
    )

    @property
    def code(self):
        return f"PT{self.pk:03d}"

    def __str__(self):
        return f"Patient: {self.user.display_name}"


class ActivityLog(models.Model):
    """Feed of notable events shown on the admin dashboard."""

    user = models.ForeignKey(User, null=True, blank=True, on_delete=models.SET_NULL, related_name="+")
    message = models.CharField(max_length=200)
    icon = models.CharField(max_length=40, default="bi-activity")
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]

    def __str__(self):
        return self.message
