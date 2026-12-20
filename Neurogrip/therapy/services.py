"""Reusable calculations for dashboards (adherence, progress, trends)."""
from datetime import timedelta

from django.db.models import Q
from django.utils import timezone

from .models import Exercise


def completed_dates(patient):
    return {
        timezone.localtime(t).date()
        for t in patient.sessions.filter(completed=True).values_list("started_at", flat=True)
    }


def adherence(patient, days=7):
    """% of the last `days` days with at least one completed session."""
    today = timezone.localdate()
    window = {today - timedelta(days=i) for i in range(days)}
    return round(100 * len(completed_dates(patient) & window) / days)


def current_streak(patient):
    dates = completed_dates(patient)
    day = timezone.localdate()
    if day not in dates:
        day -= timedelta(days=1)
    n = 0
    while day in dates:
        n += 1
        day -= timedelta(days=1)
    return n


def active_plans(patient):
    today = timezone.localdate()
    return patient.plans.filter(is_active=True, start_date__lte=today).filter(
        Q(end_date__isnull=True) | Q(end_date__gte=today)
    )


def todays_exercises(patient):
    today = timezone.localdate()
    exercises = Exercise.objects.filter(plans__in=active_plans(patient)).distinct()
    done = set(
        patient.sessions.filter(completed=True, started_at__date=today).values_list("exercise_id", flat=True)
    )
    return [{"obj": e, "done": e.id in done} for e in exercises]


def chart_data(patient, days=None, limit=40):
    qs = patient.sessions.filter(completed=True)
    if days:
        qs = qs.filter(started_at__gte=timezone.now() - timedelta(days=days))
    rows = list(qs.order_by("-started_at")[:limit])[::-1]
    return {
        "labels": [timezone.localtime(s.started_at).strftime("%d %b") for s in rows],
        "max_angle": [s.max_angle for s in rows],
        "avg_force": [s.avg_force for s in rows],
        "pain": [s.pain_score for s in rows],
    }


def patient_alerts(patient):
    last = patient.sessions.filter(completed=True).order_by("-started_at").first()
    alerts = []
    if last is None or last.started_at < timezone.now() - timedelta(days=3):
        alerts.append("No session in 3+ days")
    if last and last.pain_score is not None and last.pain_score >= 7:
        alerts.append(f"High pain ({last.pain_score}/10)")
    return alerts, last


def patient_row(patient):
    alerts, last = patient_alerts(patient)
    return {
        "patient": patient,
        "last": last,
        "alerts": alerts,
        "adherence": adherence(patient),
        "has_plan": active_plans(patient).exists(),
    }


def planned_in_range(patient, start_date, end_date):
    total = 0
    for plan in patient.plans.filter(is_active=True).prefetch_related("exercises"):
        s = max(plan.start_date, start_date)
        e = min(plan.end_date or end_date, end_date)
        if e >= s:
            total += ((e - s).days + 1) * plan.exercises.count()
    return total


def treatment_progress(patient):
    """Completed vs planned sessions across active plans (whole plan length)."""
    today = timezone.localdate()
    total = done = 0
    for plan in patient.plans.filter(is_active=True).prefetch_related("exercises"):
        end = plan.end_date or today
        if end < plan.start_date:
            continue
        total += ((end - plan.start_date).days + 1) * plan.exercises.count()
        done += plan.sessions.filter(completed=True).count()
    done = min(done, total)
    return {"done": done, "total": total, "pct": round(100 * done / total) if total else 0}


def period_completion(patient, days):
    today = timezone.localdate()
    start = today - timedelta(days=days - 1)
    total = planned_in_range(patient, start, today)
    done = patient.sessions.filter(completed=True, started_at__date__gte=start).count()
    done = min(done, total) if total else done
    return {"done": done, "total": total, "pct": round(100 * done / total) if total else 0}


def metric_summary(patient, field, days):
    """Average of `field` in the last `days` days vs the `days` before that."""
    now = timezone.now()
    start = now - timedelta(days=days)
    prev_start = start - timedelta(days=days)
    qs = patient.sessions.filter(completed=True).exclude(**{field: None})
    cur = list(qs.filter(started_at__gte=start).order_by("started_at").values_list(field, flat=True))
    prev = list(qs.filter(started_at__gte=prev_start, started_at__lt=start).values_list(field, flat=True))
    avg = sum(cur) / len(cur) if cur else None
    pavg = sum(prev) / len(prev) if prev else None
    change = round(100 * (avg - pavg) / pavg) if avg is not None and pavg else None
    return {
        "points": [round(v, 1) for v in cur],
        "value": round(avg, 1) if avg is not None else None,
        "change": change,
    }
