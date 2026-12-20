# Integrations

## Camera hand tracking

`camera/hand_tracking.py` is the original MediaPipe live tracker, preserved unchanged.
`camera/stream_to_django.py` is the Django bridge. It derives a real average bend
from the original five-finger measurements and posts it to an active session.

```powershell
pip install -r requirements-hardware.txt
python integrations/camera/stream_to_django.py --api-key <DEVICE_KEY> --session-id <OPEN_SESSION_ID>
```

It needs a camera, the included `hand_landmarker.task` asset, and a running local server.

## One hardware gateway (mandatory)

**Django `devices.command_manager.command_manager` is the only application-level
ESP8266/ESP32 movement gateway.** Patient session controls, clinician mirror assist,
manual hardware controls, and the legacy exercise simulation must call Django's
`/api/` endpoints. No browser, MediaPipe component, ML module, or secondary API may
open a direct connection to the ESP8266.

- `POST /api/hardware/servo/` — clinician/admin single-servo command.
- `POST /api/hardware/servos/` — clinician/admin coordinated five-servo batch.
- `POST /api/sessions/<id>/exercise-step/` — patient-owned active session, only when
  the exercise belongs to an active therapist-assigned plan.
- `POST /api/mirror/assist/` — clinician-only, explicit opt-in MediaPipe assist.
- `POST /api/mirror/assist-stop/` — latches stop when tracking is lost or the camera is stopped.
- `POST /api/sessions/<id>/emergency-stop/` — owner can stop their active session.
- `POST /api/hardware/stop/` and `/api/hardware/reset-stop/` — clinician/admin stop controls.

The legacy FastAPI service remains an archival prediction/chat reference. Its
hard-coded ESP IP and direct `/esp32/servo` movement endpoint have been removed.
The legacy frontend's demo movement function now targets Django's batch API and
therefore only works when served from the authenticated Django origin with a
clinician/admin login. Do not run it as an independent hardware backend.

## Safety and limitations

ML output is a suggestion only. A therapist must explicitly review and approve a
plan; a patient must then explicitly start a session and request a demo cycle.
MediaPipe assist is clinician-only and opt-in. Its webcam bend-to-servo mapping is
illustrative, smoothed, and constrained to the configured narrow angle range; it
is not a validated biomechanical calibration. The five-servo targets are sent as
one coordinated batch, but the firmware must support asynchronous target updates.
The emergency stop is software-controlled: keep a physical power disconnect within
reach during every unloaded bench test.
