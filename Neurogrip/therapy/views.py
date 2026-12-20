import csv
from datetime import timedelta

from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied

from django.contrib import messages
from django.http import HttpResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils import timezone
from django.views.decorators.http import require_POST

from accounts.activity import log
from accounts.models import PatientProfile, User
from accounts.permissions import role_required

from . import ml
from . import services as svc
from .forms import AppointmentForm, AssessmentForm, ExerciseForm, FinishSessionForm, NoteForm, PlanForm
from .models import REVIEW_LABEL, Appointment, Exercise, ExercisePlan, HandAssessment, Session, SessionReport

PATIENT = User.Role.PATIENT
THERAPIST = User.Role.THERAPIST


# ================================================================ patient
@role_required(PATIENT)
def patient_dashboard(request):
    patient, _ = PatientProfile.objects.get_or_create(user=request.user)
    todays = svc.todays_exercises(patient)
    pending = [e["obj"] for e in todays if not e["done"]]
    ctx = {
        "patient": patient,
        "exercises": todays,
        "next_ex": pending[0] if pending else None,
        "open_session": patient.sessions.filter(ended_at__isnull=True).select_related("exercise").first(),
        "last": patient.sessions.filter(completed=True).first(),
        "tp": svc.treatment_progress(patient),
        "adherence": svc.adherence(patient),
        "streak": svc.current_streak(patient),
        "next_appt": patient.appointments.filter(
            status=Appointment.Status.SCHEDULED, scheduled_at__gte=timezone.now()
        ).select_related("therapist").first(),
        "recent_sessions": patient.sessions.filter(completed=True).select_related("exercise")[:6],
    }
    return render(request, "patient/dashboard.html", ctx)


@role_required(PATIENT)
def patient_exercises(request):
    patient, _ = PatientProfile.objects.get_or_create(user=request.user)
    tab = request.GET.get("tab", "today")
    todays = svc.todays_exercises(patient)
    ctx = {"tab": tab, "open_session": patient.sessions.filter(ended_at__isnull=True).first()}
    if tab == "all":
        done_ids = {e["obj"].id for e in todays if e["done"]}
        ctx["items"] = [{"obj": e, "done": e.id in done_ids} for e in Exercise.objects.filter(is_active=True)]
    elif tab == "completed":
        ctx["sessions"] = patient.sessions.filter(completed=True).select_related("exercise")[:30]
    else:
        tab = ctx["tab"] = "today"
        ctx["items"] = todays
    return render(request, "patient/exercises.html", ctx)


@role_required(PATIENT)
def patient_progress(request):
    patient, _ = PatientProfile.objects.get_or_create(user=request.user)
    try:
        weeks = int(request.GET.get("weeks", 4))
    except ValueError:
        weeks = 4
    if weeks not in (2, 4, 8, 12):
        weeks = 4
    days = weeks * 7
    cards = [
        {"label": "Grip force (N)", **svc.metric_summary(patient, "avg_force", days)},
        {"label": "Range of motion (°)", **svc.metric_summary(patient, "max_angle", days)},
        {"label": "Muscle activity (EMG)", **svc.metric_summary(patient, "avg_emg", days)},
    ]
    ctx = {
        "weeks": weeks,
        "week_options": (2, 4, 8, 12),
        "cards": cards,
        "cards_json": [{"points": c["points"]} for c in cards],
        "completion": svc.period_completion(patient, days),
        "chart": svc.chart_data(patient, days=days, limit=80),
    }
    return render(request, "patient/progress.html", ctx)


@role_required(PATIENT)
def patient_appointments(request):
    patient, _ = PatientProfile.objects.get_or_create(user=request.user)
    now = timezone.now()
    appts = patient.appointments.select_related("therapist")
    return render(
        request,
        "patient/appointments.html",
        {
            "upcoming": appts.filter(scheduled_at__gte=now, status=Appointment.Status.SCHEDULED),
            "past": appts.filter(scheduled_at__lt=now).order_by("-scheduled_at")[:15],
        },
    )


@role_required(PATIENT)
@require_POST
def start_session(request, exercise_id):
    patient = get_object_or_404(PatientProfile, user=request.user)
    exercise = get_object_or_404(Exercise, pk=exercise_id)
    existing = patient.sessions.filter(ended_at__isnull=True).first()
    if existing:
        messages.info(request, "You already have a session in progress.")
        return redirect("session_detail", pk=existing.pk)
    plan = svc.active_plans(patient).filter(exercises=exercise).first()
    session = Session.objects.create(patient=patient, plan=plan, exercise=exercise)
    return redirect("session_detail", pk=session.pk)


@role_required(PATIENT)
def session_detail(request, pk):
    session = get_object_or_404(Session, pk=pk, patient__user=request.user)  # ownership check
    if request.method == "POST" and session.ended_at is None:
        form = FinishSessionForm(request.POST, instance=session)
        if form.is_valid():
            session_obj = form.save(commit=False)
            session_obj.finish()
            # Generate and persist the structured Ollama report for this completed session.
            from .session_analysis import generate_session_report
            generate_session_report(session_obj)
            log(f"{request.user.display_name} completed {session.exercise}", request.user, "bi-check-circle")
            messages.success(request, "Session saved. Well done!")
            return redirect("patient_dashboard")
    else:
        form = FinishSessionForm(instance=session)
    hardware_authorized = bool(
        session.plan_id and session.plan.is_active
        and session.plan.patient_id == session.patient_id
        and session.plan.exercises.filter(pk=session.exercise_id).exists()
    )
    return render(request, "patient/session.html", {
        "session": session, "form": form, "hardware_authorized": hardware_authorized,
    })


@role_required(PATIENT)
@require_POST
def session_cancel(request, pk):
    session = get_object_or_404(Session, pk=pk, patient__user=request.user, ended_at__isnull=True)
    session.delete()
    messages.info(request, "Session discarded.")
    return redirect("patient_dashboard")


# ============================================================== therapist
@role_required(THERAPIST)
def therapist_dashboard(request):
    now = timezone.now()
    today = timezone.localdate()
    me = request.user
    rows = [svc.patient_row(p) for p in me.patients.select_related("user")]
    rows.sort(key=lambda r: (-len(r["alerts"]), r["patient"].user.display_name))
    ctx = {
        "total_patients": len(rows),
        "active_sessions": Session.objects.filter(patient__therapist=me, ended_at__isnull=True).count(),
        "completed_today": Session.objects.filter(
            patient__therapist=me, completed=True, started_at__date=today
        ).count(),
        "upcoming_count": Appointment.objects.filter(
            therapist=me, status=Appointment.Status.SCHEDULED, scheduled_at__gte=now
        ).count(),
        "recent_rows": rows[:5],
        "schedule": Appointment.objects.filter(
            therapist=me, scheduled_at__date=today, status=Appointment.Status.SCHEDULED
        ).select_related("patient__user"),
    }
    return render(request, "therapist/dashboard.html", ctx)


@role_required(THERAPIST)
def therapist_patients(request):
    q = request.GET.get("q", "").strip()
    qs = request.user.patients.select_related("user")
    if q:
        qs = qs.filter(user__first_name__icontains=q) | qs.filter(user__last_name__icontains=q) | qs.filter(
            user__username__icontains=q
        )
    rows = [svc.patient_row(p) for p in qs.distinct()]
    rows.sort(key=lambda r: (-len(r["alerts"]), r["patient"].user.display_name))
    return render(request, "therapist/patients.html", {"rows": rows, "q": q})


@role_required(THERAPIST)
def patient_detail(request, pk):
    patient = get_object_or_404(PatientProfile, pk=pk, therapist=request.user)  # only own patients
    tab = request.GET.get("tab", "overview")
    plan_form, note_form, appt_form = PlanForm(), NoteForm(), AppointmentForm()
    assessment_form = AssessmentForm(initial={"clearance": True})
    base_url = reverse("patient_detail", args=[patient.pk])

    if request.method == "POST":
        kind = request.POST.get("form")
        if kind == "plan":
            tab = "plan"
            plan_form = PlanForm(request.POST)
            if plan_form.is_valid():
                plan = plan_form.save(commit=False)
                plan.patient, plan.therapist = patient, request.user
                plan.save()
                plan_form.save_m2m()
                messages.success(request, "Exercise plan created.")
                return redirect(f"{base_url}?tab=plan")
        elif kind == "toggle_plan":
            plan = get_object_or_404(ExercisePlan, pk=request.POST.get("plan_id"), patient=patient)
            plan.is_active = not plan.is_active
            plan.save(update_fields=["is_active"])
            return redirect(f"{base_url}?tab=plan")
        elif kind == "assessment":
            tab = "assessment"
            assessment_form = AssessmentForm(request.POST)
            if assessment_form.is_valid():
                a = assessment_form.save(commit=False)
                a.patient, a.assessed_by = patient, request.user
                try:
                    r = ml.predict(a.features())
                    a.suggested_label, a.confidence = r["label"], r["confidence"]
                    a.probabilities, a.safety_reasons = r["probabilities"], r["safety_reasons"]
                except ml.ModelUnavailable as exc:
                    messages.warning(request, f"Assessment saved, but the suggestion model is unavailable: {exc}")
                a.save()
                messages.success(request, "Assessment saved.")
                return redirect(f"{base_url}?tab=assessment")
        elif kind == "plan_from_assessment":
            a = get_object_or_404(HandAssessment, pk=request.POST.get("assessment_id"), patient=patient)
            exercises = ml.exercises_for_label(a.suggested_label) if a.suggested_label else []
            if request.POST.get("confirm_clinician_review") != "on":
                messages.error(request, "Review the suggestion and explicitly confirm clinician approval before creating a plan.")
            elif not a.suggested_label or a.suggested_label == REVIEW_LABEL:
                messages.error(request, "This assessment needs clinician review; no plan was created.")
            elif not a.clearance or a.contraindication or a.pain >= 8:
                messages.error(request, "Safety flags prevent automatic plan creation. Complete a separate clinical review first.")
            elif not exercises:
                messages.error(request, f"No active library exercise is named '{a.suggestion_display}'. Add it to the library first.")
            else:
                plan = ExercisePlan.objects.create(
                    patient=patient, therapist=request.user,
                    notes=f"Clinician-reviewed plan based on the {a.created_at:%d %b %Y} demo model suggestion: {a.suggestion_display}. Hardware movement remains subject to patient session controls.",
                )
                plan.exercises.set(exercises)
                messages.success(request, "Clinician-approved plan created. The patient can start a session; glove movement still requires an explicit action.")
                return redirect(f"{base_url}?tab=plan")
            tab = "assessment"
        elif kind == "note":
            tab = "notes"
            note_form = NoteForm(request.POST)
            if note_form.is_valid():
                note = note_form.save(commit=False)
                note.patient, note.author = patient, request.user
                note.save()
                messages.success(request, "Note saved.")
                return redirect(f"{base_url}?tab=notes")
        elif kind == "appointment":
            tab = "overview"
            appt_form = AppointmentForm(request.POST)
            if appt_form.is_valid():
                appt = appt_form.save(commit=False)
                appt.patient, appt.therapist = patient, request.user
                appt.save()
                messages.success(request, "Appointment scheduled.")
                return redirect(base_url)

    if tab not in ("overview", "plan", "progress", "assessment", "notes"):
        tab = "overview"
    ctx = {
        "patient": patient,
        "tab": tab,
        "plan_form": plan_form,
        "note_form": note_form,
        "appt_form": appt_form,
        "assessment_form": assessment_form,
        "score_fields": [assessment_form[n] for n in AssessmentForm.SCORE_FIELDS],
        "symptom_fields": [assessment_form[n] for n in AssessmentForm.SYMPTOM_FIELDS],
        "safety_fields": [assessment_form[n] for n in AssessmentForm.SAFETY_FIELDS],
        "assessments": patient.assessments.select_related("assessed_by")[:8],
        "plans": patient.plans.prefetch_related("exercises")[:8],
        "sessions": patient.sessions.filter(completed=True).select_related("exercise")[:10],
        "notes": patient.notes.select_related("author")[:20],
        "appointments": patient.appointments.filter(
            status=Appointment.Status.SCHEDULED, scheduled_at__gte=timezone.now()
        )[:5],
        "chart": svc.chart_data(patient),
        "adherence": svc.adherence(patient),
        "streak": svc.current_streak(patient),
        "tp": svc.treatment_progress(patient),
        "has_plan": svc.active_plans(patient).exists(),
        "last": patient.sessions.filter(completed=True).first(),
    }
    return render(request, "therapist/patient_detail.html", ctx)


@role_required(THERAPIST)
def export_sessions_csv(request, pk):
    patient = get_object_or_404(PatientProfile, pk=pk, therapist=request.user)
    resp = HttpResponse(content_type="text/csv")
    resp["Content-Disposition"] = f'attachment; filename="sessions_{patient.user.username}.csv"'
    w = csv.writer(resp)
    w.writerow(["started_at", "exercise", "reps", "pain", "max_angle", "avg_force", "avg_emg", "notes"])
    for s in patient.sessions.filter(completed=True).select_related("exercise").order_by("started_at"):
        w.writerow([
            timezone.localtime(s.started_at).isoformat(timespec="minutes"),
            s.exercise.name if s.exercise else "",
            s.reps_completed, s.pain_score, s.max_angle, s.avg_force, s.avg_emg, s.notes,
        ])
    return resp


@role_required(THERAPIST)
def therapist_plans(request):
    plans = (
        ExercisePlan.objects.filter(patient__therapist=request.user)
        .select_related("patient__user")
        .prefetch_related("exercises")
    )
    return render(request, "therapist/plans.html", {"plans": plans})


@role_required(THERAPIST)
def exercise_library(request):
    return render(request, "therapist/exercises.html", {"exercises": Exercise.objects.all()})


@role_required(THERAPIST)
def exercise_create(request):
    form = ExerciseForm(request.POST or None, request.FILES or None)
    if request.method == "POST" and form.is_valid():
        exercise = form.save()
        messages.success(request, f"Exercise '{exercise.name}' added to the library.")
        return redirect("exercise_library")
    return render(request, "therapist/exercise_form.html", {"form": form})


@role_required(THERAPIST)
def therapist_sessions(request):
    tab = request.GET.get("tab", "all")
    qs = Session.objects.filter(patient__therapist=request.user).select_related("patient__user", "exercise")
    if tab == "active":
        qs = qs.filter(ended_at__isnull=True)
    elif tab == "completed":
        qs = qs.filter(completed=True)
    else:
        tab = "all"
    return render(request, "therapist/sessions.html", {"sessions": qs[:60], "tab": tab})



@login_required
def report_history(request):
    """Role-scoped AI report history and on-demand generation for completed sessions."""
    user = request.user
    if user.role == User.Role.PATIENT:
        sessions = Session.objects.filter(patient__user=user, completed=True)
        reports = SessionReport.objects.filter(session__patient__user=user)
    elif user.role == User.Role.THERAPIST:
        sessions = Session.objects.filter(patient__therapist=user, completed=True)
        reports = SessionReport.objects.filter(session__patient__therapist=user)
    elif user.role == User.Role.ADMIN:
        sessions = Session.objects.filter(completed=True)
        reports = SessionReport.objects.all()
    else:
        raise PermissionDenied

    if request.method == "POST":
        session_id = request.POST.get("session_id")
        session = get_object_or_404(sessions.select_related("patient__user", "exercise"), pk=session_id)
        from .session_analysis import generate_session_report
        report = generate_session_report(session)
        if report.status == SessionReport.Status.GENERATED:
            messages.success(request, f"Report generated for session #{session.pk}.")
        else:
            messages.error(request, f"Report generation failed: {report.error_message}")
        return redirect("report_history")

    return render(request, "therapy/report_history.html", {
        "reports": reports.select_related("session__patient__user", "session__exercise")[:100],
        "sessions": sessions.select_related("patient__user", "exercise")[:100],
    })

@role_required(THERAPIST)
def therapist_reports(request):
    patients = request.user.patients.select_related("user")
    pid = request.GET.get("patient", "")
    try:
        days = int(request.GET.get("days", 30))
    except ValueError:
        days = 30
    if days not in (7, 30, 90):
        days = 30
    selected = patients.filter(pk=pid) if pid.isdigit() else patients
    since = timezone.now() - timedelta(days=days)

    rows, changes = [], {"avg_force": [], "max_angle": [], "avg_emg": []}
    for p in selected:
        alerts, _ = svc.patient_alerts(p)
        rows.append({
            "patient": p,
            "sessions": p.sessions.filter(completed=True, started_at__gte=since).count(),
            "progress": svc.treatment_progress(p)["pct"],
            "alerts": alerts,
            "has_plan": svc.active_plans(p).exists(),
        })
        for field in changes:
            c = svc.metric_summary(p, field, days)["change"]
            if c is not None:
                changes[field].append(c)
    avg = lambda xs: round(sum(xs) / len(xs)) if xs else 0  # noqa: E731
    improvement = {
        "labels": ["Grip force", "Range of motion", "EMG"],
        "values": [avg(changes["avg_force"]), avg(changes["max_angle"]), avg(changes["avg_emg"])],
    }

    if request.GET.get("download"):
        resp = HttpResponse(content_type="text/csv")
        resp["Content-Disposition"] = f'attachment; filename="report_{days}d.csv"'
        w = csv.writer(resp)
        w.writerow(["patient", "patient_id", f"sessions_last_{days}d", "treatment_progress_pct", "alerts"])
        for r in rows:
            w.writerow([r["patient"].user.display_name, r["patient"].code, r["sessions"], r["progress"], "; ".join(r["alerts"])])
        log(f"Report generated by {request.user.display_name}", request.user, "bi-file-earmark-text")
        return resp

    ctx = {
        "rows": rows,
        "patients": patients,
        "pid": pid,
        "days": days,
        "day_options": (7, 30, 90),
        "improvement": improvement,
    }
    return render(request, "therapist/reports.html", ctx)
