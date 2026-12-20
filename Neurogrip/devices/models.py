import secrets
from datetime import timedelta

from django.db import models
from django.utils import timezone

from accounts.models import PatientProfile
from therapy.models import Session


def generate_api_key():
    return secrets.token_urlsafe(24)


class Device(models.Model):
    class Status(models.TextChoices):
        ACTIVE = "active", "Active"
        INACTIVE = "inactive", "Inactive"
        MAINTENANCE = "maintenance", "Maintenance"

    serial_number = models.CharField(max_length=60, unique=True)
    patient = models.ForeignKey(
        PatientProfile, null=True, blank=True, on_delete=models.SET_NULL, related_name="devices"
    )
    firmware_version = models.CharField(max_length=30, blank=True)
    status = models.CharField(max_length=15, choices=Status.choices, default=Status.ACTIVE)
    last_seen = models.DateTimeField(null=True, blank=True)
    api_key = models.CharField(max_length=64, unique=True, default=generate_api_key, editable=False)
    battery_level = models.PositiveSmallIntegerField(null=True, blank=True, help_text="percent")

    @property
    def is_online(self):
        return bool(self.last_seen and timezone.now() - self.last_seen < timedelta(minutes=10))

    def __str__(self):
        return self.serial_number


class SensorReading(models.Model):
    session = models.ForeignKey(Session, on_delete=models.CASCADE, related_name="readings")
    timestamp = models.DateTimeField()
    finger_angle = models.FloatField(null=True, blank=True, help_text="degrees")
    grip_force = models.FloatField(null=True, blank=True, help_text="newtons")
    emg = models.FloatField(null=True, blank=True, help_text="microvolts / normalised")

    class Meta:
        ordering = ["timestamp"]
        indexes = [models.Index(fields=["session", "timestamp"])]
