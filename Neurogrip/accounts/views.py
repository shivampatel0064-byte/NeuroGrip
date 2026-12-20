from datetime import timedelta

import django
from django.conf import settings
from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied
from django.db.models import Count, Q
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils import timezone
from django.views.decorators.http import require_POST

from devices.forms import DeviceForm
from devices.models import Device
from therapy import services as svc
from therapy.models import Session

from .activity import log
from .forms import ProfileForm, UserCreateForm
from .models import ActivityLog, PatientProfile, User
from .permissions import role_required

ADMIN = User.Role.ADMIN

ROLE_HOME = {
    User.Role.PATIENT: "patient_dashboard",
    User.Role.THERAPIST: "therapist_dashboard",
    User.Role.ADMIN: "admin_dashboard",
}


@login_required
def role_redirect(request):
    target = ROLE_HOME.get(request.user.role)
    if not target:
        raise PermissionDenied
    return redirect(target)


@login_required
def profile(request):
    form = ProfileForm(request.POST or None, instance=request.user)
    edit = request.GET.get("edit") == "1"
    if request.method == "POST":
        if form.is_valid():
            form.save()
            messages.success(request, "Profile updated.")
            return redirect("profile")
        edit = True
    extra = {}
    if request.user.role == User.Role.PATIENT:
        extra["patient"] = PatientProfile.objects.filter(user=request.user).select_related("therapist").first()
    return render(request, "accounts/profile.html", {"form": form, "edit": edit, **extra})


# ------------------------------------------------------------------ admin
@role_required(ADMIN)
def admin_dashboard(request):
    online = [d for d in Device.objects.all() if d.is_online]
    ctx = {
        "total_users": User.objects.count(),
        "patients_count": User.objects.filter(role=User.Role.PATIENT).count(),
        "therapists_count": User.objects.filter(role=User.Role.THERAPIST).count(),
        "devices_count": Device.objects.count(),
        "devices_online": len(online),
        "activity": ActivityLog.objects.all()[:6],
        "unassigned": PatientProfile.objects.filter(therapist__isnull=True).select_related("user"),
        "therapists": User.objects.filter(role=User.Role.THERAPIST).order_by("username"),
        "sessions_today": Session.objects.filter(started_at__date=timezone.localdate()).count(),
    }
    return render(request, "manage/dashboard.html", ctx)


@role_required(ADMIN)
def user_list(request):
    role = request.GET.get("role", "patient")
    if role not in User.Role.values:
        role = "patient"
    q = request.GET.get("q", "").strip()
    users = User.objects.filter(role=role).order_by("first_name", "username")
    if q:
        users = users.filter(
            Q(username__icontains=q) | Q(first_name__icontains=q) | Q(last_name__icontains=q) | Q(email__icontains=q)
        )
    return render(request, "manage/users.html", {"users": users, "role": role, "q": q})


@role_required(ADMIN)
def user_create(request):
    form = UserCreateForm(request.POST or None, initial={"role": request.GET.get("role", "patient")})
    if request.method == "POST" and form.is_valid():
        user = form.save()
        messages.success(request, f"Created {user.get_role_display()} '{user.username}'.")
        return redirect(f"{reverse('admin_users')}?role={user.role}")
    return render(request, "manage/user_form.html", {"form": form})


@role_required(ADMIN)
@require_POST
def toggle_user(request, pk):
    user = get_object_or_404(User, pk=pk)
    if user.pk == request.user.pk:
        messages.error(request, "You can't deactivate your own account.")
    else:
        user.is_active = not user.is_active
        user.save(update_fields=["is_active"])
        messages.success(request, f"{user.username} is now {'active' if user.is_active else 'inactive'}.")
    return redirect(f"{reverse('admin_users')}?role={user.role}")


@role_required(ADMIN)
def admin_patients(request):
    q = request.GET.get("q", "").strip()
    qs = PatientProfile.objects.select_related("user", "therapist").order_by("user__first_name", "user__username")
    if q:
        qs = qs.filter(Q(user__username__icontains=q) | Q(user__first_name__icontains=q) | Q(user__last_name__icontains=q))
    rows = [{"p": p, "adherence": svc.adherence(p), "device": p.devices.first()} for p in qs[:100]]
    return render(
        request,
        "manage/patients.html",
        {"rows": rows, "q": q, "therapists": User.objects.filter(role=User.Role.THERAPIST)},
    )


@role_required(ADMIN)
@require_POST
def assign_patient(request, pk):
    patient = get_object_or_404(PatientProfile, pk=pk)
    therapist_id = request.POST.get("therapist")
    if therapist_id:
        patient.therapist = get_object_or_404(User, pk=therapist_id, role=User.Role.THERAPIST)
    else:
        patient.therapist = None
    patient.save()
    messages.success(request, f"Updated therapist for {patient.user.display_name}.")
    nxt = request.POST.get("next")
    return redirect(nxt if nxt in ("admin_patients", "admin_dashboard", "admin_users") else "admin_dashboard")


@role_required(ADMIN)
def admin_therapists(request):
    therapists = User.objects.filter(role=User.Role.THERAPIST).annotate(n_patients=Count("patients")).order_by("first_name")
    return render(request, "manage/therapists.html", {"therapists": therapists})


@role_required(ADMIN)
def device_list(request):
    form = DeviceForm(request.POST or None)
    if request.method == "POST" and form.is_valid():
        device = form.save()
        log(f"Device registered: {device.serial_number}", request.user, "bi-cpu")
        messages.success(request, f"Device {device.serial_number} registered. API key: {device.api_key}")
        return redirect("admin_devices")
    devices = Device.objects.select_related("patient__user").order_by("serial_number")
    return render(request, "manage/devices.html", {"devices": devices, "form": form, "show_modal": request.method == "POST"})


@role_required(ADMIN)
def admin_reports(request):
    today = timezone.localdate()
    days = [today - timedelta(days=i) for i in range(13, -1, -1)]
    since = timezone.now() - timedelta(days=14)
    counts = {d: 0 for d in days}
    for t in Session.objects.filter(completed=True, started_at__gte=since).values_list("started_at", flat=True):
        d = timezone.localtime(t).date()
        if d in counts:
            counts[d] += 1
    rows = []
    for t in User.objects.filter(role=User.Role.THERAPIST).order_by("first_name"):
        pts = list(t.patients.all())
        avg = round(sum(svc.adherence(p) for p in pts) / len(pts)) if pts else 0
        rows.append({"t": t, "patients": len(pts), "adherence": avg})
    chart = {"labels": [d.strftime("%d %b") for d in days], "values": [counts[d] for d in days]}
    return render(request, "manage/reports.html", {"chart": chart, "rows": rows, "total": sum(counts.values())})


@role_required(ADMIN)
def admin_settings(request):
    ctx = {
        "debug": settings.DEBUG,
        "time_zone": settings.TIME_ZONE,
        "database": settings.DATABASES["default"]["ENGINE"].rsplit(".", 1)[-1],
        "django_version": django.get_version(),
        "api_url": request.build_absolute_uri(reverse("api_readings")),
    }
    return render(request, "manage/settings.html", ctx)
