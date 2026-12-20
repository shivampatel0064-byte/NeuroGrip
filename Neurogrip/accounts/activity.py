from .models import ActivityLog


def log(message, user=None, icon="bi-activity"):
    ActivityLog.objects.create(user=user, message=message[:200], icon=icon)
