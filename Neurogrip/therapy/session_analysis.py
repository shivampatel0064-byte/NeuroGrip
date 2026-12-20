import json
import os
from urllib.request import Request, urlopen

from django.utils import timezone

from .models import Session, SessionReport

OLLAMA_URL = os.getenv("OLLAMA_BASE_URL", "http://127.0.0.1:11434").rstrip("/")
OLLAMA_MODEL = os.getenv("OLLAMA_MODEL", "llama3.2:3b")


def get_session_data(session):
    previous_session = (
        Session.objects.filter(
            patient=session.patient,
            exercise=session.exercise,
            completed=True,
            ended_at__lt=session.started_at,
        )
        .exclude(pk=session.pk)
        .order_by("-ended_at")
        .first()
    )
    previous_data = None
    if previous_session:
        previous_data = {
            "reps_completed": previous_session.reps_completed,
            "duration_minutes": previous_session.duration_minutes,
            "pain_score": previous_session.pain_score,
            "max_angle": previous_session.max_angle,
            "avg_force": previous_session.avg_force,
        }

    return {
        "patient_id": session.patient_id,
        "exercise": session.exercise.name if session.exercise else "Not recorded",
        "target_repetitions": session.exercise.target_reps if session.exercise else None,
        "completed_repetitions": session.reps_completed,
        "duration_minutes": session.duration_minutes,
        "pain_score": session.pain_score,
        "max_angle": session.max_angle,
        "average_force": session.avg_force,
        "average_emg": session.avg_emg,
        "previous_same_exercise_session": previous_data,
    }


def generate_session_report(session):
    report, _ = SessionReport.objects.get_or_create(session=session)
    report.status = SessionReport.Status.PENDING
    report.error_message = ""
    report.save(update_fields=["status", "error_message", "updated_at"])

    session_data = get_session_data(session)
    prompt = f"""You are a rehabilitation session reporting assistant.
Analyze only the actual data below. Return valid JSON only, using exactly these keys:
session_summary, performance_analysis, repetition_analysis, pain_analysis,
duration_analysis, movement_analysis, previous_session_comparison,
performance_observations, missing_data, therapist_review_notes, final_summary.

SESSION DATA:
{json.dumps(session_data, indent=2)}

Rules: do not invent measurements or observations; do not infer effort; do not
compare before/after pain because only one pain score is recorded; compare prior
sessions only if prior data exists; identify unavailable measurements; calculate
completion percentage only when target repetitions exist; do not diagnose or
prescribe treatment."""

    payload = {
        "model": OLLAMA_MODEL,
        "prompt": prompt,
        "stream": False,
        "format": "json",
        "options": {"temperature": 0.2},
    }
    try:
        request = Request(
            f"{OLLAMA_URL}/api/generate",
            data=json.dumps(payload).encode("utf-8"),
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        with urlopen(request, timeout=120) as response:
            result = json.loads(response.read().decode("utf-8"))
        report_data = json.loads(result.get("response", ""))
        if not isinstance(report_data, dict):
            raise ValueError("Ollama returned an invalid report format.")
        report.report_data = report_data
        report.report_text = json.dumps(report_data, indent=2, ensure_ascii=False)
        report.status = SessionReport.Status.GENERATED
        report.model_name = OLLAMA_MODEL
        report.generated_at = timezone.now()
        report.error_message = ""
        report.save()
    except Exception as exc:
        report.status = SessionReport.Status.FAILED
        report.error_message = str(exc)
        report.save()
    return report
