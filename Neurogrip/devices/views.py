import json

from django.contrib.auth.decorators import login_required
from django.conf import settings
from django.core.exceptions import PermissionDenied
from django.http import JsonResponse
from django.shortcuts import get_object_or_404
from django.shortcuts import render
from django.utils import timezone
from django.utils.dateparse import parse_datetime
from django.views.decorators.csrf import csrf_exempt
from django.views.decorators.http import require_POST

from accounts.models import User
from therapy.models import Session

from .models import Device, SensorReading
from .services import IntegrationUnavailable, ask_local_assistant, esp32_status
from .command_manager import CommandError, command_manager

MAX_BATCH = 500


def _num(value):
    try:
        return None if value is None else float(value)
    except (TypeError, ValueError):
        return None


@login_required
def hardware_console(request):
    """Manual-control UI. It stays read-only until an ESP32 is configured."""
    if request.user.role not in (User.Role.THERAPIST, User.Role.ADMIN):
        raise PermissionDenied
    return render(request, "devices/hardware_console.html", {"hardware": esp32_status()})


@csrf_exempt  # devices authenticate with an API key, not a browser session
@require_POST
def ingest_readings(request):
    """
    POST /api/readings/   header: X-API-Key: <device key>
    body: {"session_id": 12, "readings": [{"timestamp": ISO8601, "finger_angle": 40.2,
                                            "grip_force": 12.5, "emg": 0.31}, ...]}
    """
    device = Device.objects.filter(
        api_key=request.headers.get("X-API-Key", ""), status=Device.Status.ACTIVE
    ).first()
    if device is None:
        return JsonResponse({"error": "invalid or inactive API key"}, status=401)
    if device.patient_id is None:
        return JsonResponse({"error": "device is not assigned to a patient"}, status=400)
    try:
        payload = json.loads(request.body or b"{}")
    except json.JSONDecodeError:
        return JsonResponse({"error": "invalid JSON"}, status=400)

    session = Session.objects.filter(
        pk=payload.get("session_id"), patient_id=device.patient_id, ended_at__isnull=True
    ).first()
    if session is None:
        return JsonResponse({"error": "no open session with that id for this device's patient"}, status=404)

    now = timezone.now()
    objs = []
    for r in (payload.get("readings") or [])[:MAX_BATCH]:
        if not isinstance(r, dict):
            continue
        ts = parse_datetime(str(r.get("timestamp", ""))) or now
        if timezone.is_naive(ts):
            ts = timezone.make_aware(ts)
        objs.append(
            SensorReading(
                session=session,
                timestamp=ts,
                finger_angle=_num(r.get("finger_angle")),
                grip_force=_num(r.get("grip_force")),
                emg=_num(r.get("emg")),
            )
        )
    SensorReading.objects.bulk_create(objs)
    device.last_seen = now
    fields = ["last_seen"]
    battery = _num(payload.get("battery"))
    if battery is not None:
        device.battery_level = max(0, min(100, int(battery)))
        fields.append("battery_level")
    device.save(update_fields=fields)
    return JsonResponse({"saved": len(objs)})


@login_required
def session_readings(request, pk):
    """Latest readings for the live chart. Visible to the owner, their therapist, or an admin."""
    session = get_object_or_404(Session.objects.select_related("patient"), pk=pk)
    u = request.user
    allowed = (
        u.role == User.Role.ADMIN
        or (u.role == User.Role.PATIENT and session.patient.user_id == u.id)
        or (u.role == User.Role.THERAPIST and session.patient.therapist_id == u.id)
    )
    if not allowed:
        raise PermissionDenied
    rows = list(session.readings.order_by("-timestamp")[:60])[::-1]
    return JsonResponse(
        {
            "ended": session.ended_at is not None,
            "readings": [
                {
                    "t": timezone.localtime(r.timestamp).strftime("%H:%M:%S"),
                    "angle": r.finger_angle,
                    "force": r.grip_force,
                    "emg": r.emg,
                }
                for r in rows
            ],
        }
    )


@login_required
def hardware_status(request):
    """Therapist/admin-visible status for the optional ESP32 integration."""
    if request.user.role not in (User.Role.THERAPIST, User.Role.ADMIN):
        raise PermissionDenied
    return JsonResponse(esp32_status())


def _require_hardware_operator(request):
    if request.user.role not in (User.Role.THERAPIST, User.Role.ADMIN):
        raise PermissionDenied


@login_required
@require_POST
def servo_command(request):
    """Single-servo command routed through the centralized command manager."""
    _require_hardware_operator(request)
    try:
        data = json.loads(request.body or b"{}")
        result = command_manager.send_servo(
            servo_id=data["servo_id"], angle=data["angle"], speed=data.get("speed", 30)
        )
    except (json.JSONDecodeError, KeyError, TypeError, ValueError) as exc:
        return JsonResponse({"error": f"Invalid servo command: {exc}"}, status=400)
    except CommandError as exc:
        return JsonResponse({"error": str(exc)}, status=503)
    return JsonResponse({"status": "sent", **result})


@login_required
@require_POST
def servo_batch_command(request):
    """Submit multiple servo targets as one non-interleavable command batch."""
    _require_hardware_operator(request)
    try:
        data = json.loads(request.body or b"{}")
        commands = data["commands"]
        result = command_manager.send_batch(commands)
    except (json.JSONDecodeError, KeyError, TypeError, ValueError) as exc:
        return JsonResponse({"error": f"Invalid servo batch: {exc}"}, status=400)
    except CommandError as exc:
        return JsonResponse({"error": str(exc)}, status=503)
    return JsonResponse(result)


@login_required
@require_POST
def hardware_home(request):
    _require_hardware_operator(request)
    try:
        return JsonResponse({"status": "sent", **command_manager.home()})
    except CommandError as exc:
        return JsonResponse({"error": str(exc)}, status=503)


@login_required
@require_POST
def hardware_emergency_stop(request):
    _require_hardware_operator(request)
    try:
        return JsonResponse({"status": "stopped", "device": command_manager.emergency_stop()})
    except CommandError as exc:
        return JsonResponse({"error": str(exc)}, status=503)


@login_required
@require_POST
def hardware_reset_stop(request):
    _require_hardware_operator(request)
    try:
        return JsonResponse({"status": "reset", "device": command_manager.reset_emergency_stop()})
    except CommandError as exc:
        return JsonResponse({"error": str(exc)}, status=503)


@login_required
@require_POST
def assistant_chat(request):
    """Optional local Ollama proxy, restricted to clinicians and administrators."""
    if request.user.role not in (User.Role.THERAPIST, User.Role.ADMIN):
        raise PermissionDenied
    try:
        message = json.loads(request.body or b"{}").get("message", "").strip()
    except json.JSONDecodeError:
        message = ""
    if not message:
        return JsonResponse({"error": "A message is required."}, status=400)
    if len(message) > 2000:
        return JsonResponse({"error": "Message is too long."}, status=400)
    try:
        return JsonResponse({"reply": ask_local_assistant(message)})
    except IntegrationUnavailable as exc:
        return JsonResponse({"error": str(exc)}, status=503)


@login_required
def hand_mirror(request):
    """Live browser mirror; no patient session is required for bench testing."""
    if request.user.role not in (User.Role.PATIENT, User.Role.THERAPIST, User.Role.ADMIN):
        raise PermissionDenied
    return render(request, "devices/hand_mirror.html", {
        "can_control": request.user.role in (User.Role.THERAPIST, User.Role.ADMIN),
    })


@login_required
@require_POST
def mirror_assist_command(request):
    """Session-independent clinician bench-test feed routed through CommandManager."""
    if request.user.role not in (User.Role.THERAPIST, User.Role.ADMIN):
        raise PermissionDenied
    try:
        data = json.loads(request.body or b"{}")
        if not isinstance(data, dict):
            return JsonResponse({"error": "Request body must be a JSON object."}, status=400)
        if data.get("enabled") is not True:
            return JsonResponse({"error": "Mirror assist is not enabled."}, status=400)
        bends = data.get("bends")
        speed = int(data.get("speed", 30))
        if not 15 <= speed <= 100:
            return JsonResponse({"error": "Speed must be between 15 and 100."}, status=400)
        result = command_manager.send_mirror_bends(bends, speed=speed)
    except (json.JSONDecodeError, TypeError, ValueError) as exc:
        return JsonResponse({"error": f"Invalid mirror movement data: {exc}"}, status=400)
    except CommandError as exc:
        return JsonResponse({"error": str(exc)}, status=503)
    return JsonResponse(result)


@login_required
@require_POST
def mirror_assist_stop(request):
    """Emergency-stop mirror-driven movement without requiring a patient session."""
    if request.user.role not in (User.Role.THERAPIST, User.Role.ADMIN):
        raise PermissionDenied
    try:
        data = json.loads(request.body or b"{}")
        if not isinstance(data, dict):
            return JsonResponse({"error": "Request body must be a JSON object."}, status=400)
        result = command_manager.emergency_stop()
    except (json.JSONDecodeError, TypeError, ValueError) as exc:
        return JsonResponse({"error": f"Invalid mirror stop request: {exc}"}, status=400)
    except CommandError as exc:
        return JsonResponse({"error": str(exc)}, status=503)
    return JsonResponse({"status": "stopped", "reason": data.get("reason", "mirror assist stopped"), "device": result})

@login_required
@require_POST
def session_exercise_step(request, pk):
    """Run one therapist-plan-authorized open/close step for the owning patient."""
    if request.user.role != User.Role.PATIENT:
        raise PermissionDenied
    session = get_object_or_404(Session, pk=pk, patient__user=request.user, ended_at__isnull=True)
    if (not session.plan_id or not session.plan.is_active
            or session.plan.patient_id != session.patient_id
            or not session.plan.exercises.filter(pk=session.exercise_id).exists()):
        return JsonResponse({"error": "This session is not part of an active therapist-assigned plan."}, status=403)
    try:
        data = json.loads(request.body or b"{}")
        if not isinstance(data, dict):
            return JsonResponse({"error": "Request body must be a JSON object."}, status=400)
        step = data.get("step")
        if step not in ("open", "close"):
            return JsonResponse({"error": "Step must be 'open' or 'close'."}, status=400)
        angle = int(getattr(settings, "SERVO_OPEN_ANGLE", 82) if step == "open" else getattr(settings, "SERVO_CLOSE_ANGLE", 98))
        speed = int(data.get("speed", 80))
        result = command_manager.send_batch([
            {"servo_id": servo_id, "angle": angle, "speed": speed}
            for servo_id in range(1, 6)
        ])
    except (json.JSONDecodeError, TypeError, ValueError) as exc:
        return JsonResponse({"error": f"Invalid exercise command: {exc}"}, status=400)
    except CommandError as exc:
        return JsonResponse({"error": str(exc)}, status=503)
    return JsonResponse({"status": "step_completed", "step": step, "command_result": result})


@login_required
@require_POST
def session_emergency_stop(request, pk):
    """Let the owner of an active session immediately stop movement."""
    session = get_object_or_404(Session, pk=pk, patient__user=request.user, ended_at__isnull=True)
    if request.user.role != User.Role.PATIENT:
        raise PermissionDenied
    try:
        return JsonResponse({"status": "stopped", "device": command_manager.emergency_stop()})
    except CommandError as exc:
        return JsonResponse({"error": str(exc)}, status=503)
