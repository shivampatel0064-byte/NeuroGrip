from django.contrib import admin

from .models import Device, SensorReading


@admin.register(Device)
class DeviceAdmin(admin.ModelAdmin):
    list_display = ("serial_number", "patient", "status", "firmware_version", "battery_level", "last_seen")
    readonly_fields = ("api_key",)


@admin.register(SensorReading)
class SensorReadingAdmin(admin.ModelAdmin):
    list_display = ("session", "timestamp", "finger_angle", "grip_force", "emg")
