"""Optional hardware and local-AI adapters.

The Django application never requires ESP32 or Ollama to be online.  These
adapters turn connection failures into explicit, user-facing integration errors
instead of breaking the dashboards.
"""
import json
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen

from django.conf import settings

from .command_manager import CommandError, command_manager


class IntegrationUnavailable(RuntimeError):
    """The optional service is disabled or cannot be reached."""


def _read_json(request, *, timeout=5):
    try:
        with urlopen(request, timeout=timeout) as response:
            raw = response.read().decode("utf-8")
    except (HTTPError, URLError, OSError, TimeoutError) as exc:
        raise IntegrationUnavailable(str(exc)) from exc
    try:
        return json.loads(raw) if raw else {}
    except json.JSONDecodeError:
        return {"raw_response": raw}


def esp32_status():
    if not command_manager.base_url:
        return {"configured": False, "connected": False, "message": "ESP32_BASE_URL is not configured."}
    try:
        status = command_manager.status()
    except CommandError as exc:
        return {"configured": True, "connected": False, "message": str(exc)}
    return {"configured": True, "connected": True, "device": status}


def send_servo_command(*, servo_id, angle, speed):
    """Backward-compatible entry point; all movement is delegated centrally."""
    try:
        return command_manager.send_servo(servo_id=servo_id, angle=angle, speed=speed)
    except CommandError as exc:
        raise IntegrationUnavailable(str(exc)) from exc


def ask_local_assistant(message):
    """Use the legacy project's local Ollama integration when installed."""
    payload = {
        "model": settings.OLLAMA_MODEL,
        "stream": False,
        "messages": [
            {"role": "system", "content": (
                "You are RehabFlex's informational assistant. Never diagnose, prescribe, "
                "invent patient data, or claim clinical validation. Ask a clinician to review "
                "patient-specific decisions."
            )},
            {"role": "user", "content": message},
        ],
    }
    request = Request(
        f"{settings.OLLAMA_BASE_URL}/api/chat",
        data=json.dumps(payload).encode("utf-8"),
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    data = _read_json(request, timeout=60)
    reply = data.get("message", {}).get("content")
    if not reply:
        raise IntegrationUnavailable("Ollama returned an unexpected response.")
    return reply
