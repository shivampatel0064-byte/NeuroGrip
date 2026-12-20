# RehabFlex project-wide servo command audit

## Required invariant

There is one application-level transport gateway to the NodeMCU/ESP8266:

`devices.command_manager.command_manager`

Only `devices/command_manager.py` contains the low-level HTTP transport to the
ESP device. `devices.services.esp32_status()` also delegates health reads to this
manager. Other modules call manager-backed Django endpoints; they do not build
ESP URLs or open ESP connections.

## Entry-point audit

| Source / feature | Entry point | Routing / authorization |
| --- | --- | --- |
| Patient Dashboard | Dashboard's active-session link → `templates/patient/session.html` | Patient explicitly runs a cycle; API verifies session ownership and an active therapist-assigned plan. |
| Exercise simulation | `integrations/legacy_fastapi/frontend/script.js` | Maps the simulation profile to 0°–180° and sends one five-servo batch to Django `/api/hardware/servos/`; legacy FastAPI has no ESP URL or servo endpoint. UI requires clinician acknowledgement; Django still enforces therapist/admin role. |
| MediaPipe mirror | `static/js/hand-mirror.js` | Sends smoothed finger-bend data to `/api/mirror/assist/`; explicit clinician toggle, active assigned session, server-side checks, 1-second browser throttle and 0.75-second manager throttle. Tracking loss for >1.2 seconds or stopping the camera requests a latched emergency stop. |
| ML assessment | `therapy/views.py`, `templates/therapist/patient_detail.html` | Model output is only a suggestion. A therapist must check an explicit approval box and create an active plan. The patient then starts a session and explicitly requests a demo movement cycle. |
| Hardware Console | `templates/devices/hardware_console.html` | Single, coordinated batch, home, emergency stop and reset APIs all call the same manager. |
| Legacy service | `integrations/legacy_fastapi/backend/main.py` | Direct `/esp32/servo` and `/esp32/health` routes and the hard-coded IP were removed. Prediction/chat functions remain archival. |
| Python camera bridge | `integrations/camera/stream_to_django.py` | Sensor-reading ingestion only; no servo movement request. |
| Fake glove simulator | `devices/management/commands/simulate_glove.py` | Sensor-reading ingestion only; no servo movement request. |

## Firmware contract

The manager sends a full five-servo batch to the firmware's `/batch` route. The
firmware validates all five IDs, angles and per-servo delay values before applying
any target, so the five target positions are applied atomically. The firmware
moves each servo asynchronously and reports `moving` through `/health`.

- Servo IDs: 1–5.
- Default software-permitted prototype angle window: 0°–180°.
- Patient session demo open/close targets: 82° / 98° by default; these can be configured independently after unloaded mechanical calibration.
- Speed parameter is delay in ms/degree: 15 is faster; 100 is slower.
- Emergency stop latches until a clinician/admin resets it.

## Explicit limitations

- The Python lock is process-local. Multi-worker deployment requires a shared
  queue/lock (for example Redis) before production use.
- The included firmware is a reference sketch and has not been compiled or flashed
  to the user's physical NodeMCU in this environment.
- The 0°–180° range is a software command allowance for the prototype, not proof
  that the physical linkage can safely travel the full range. Calibrate each finger
  unloaded; narrow the configured limits if the linkage binds or the servo stalls.
- MediaPipe angle estimates and their mapping to servo targets are illustrative,
  not biomechanically calibrated. A camera/controller feedback loop may behave
  differently once the glove is physically attached.
- The ML model uses demo/synthetic data and is not clinically validated.
- Software emergency stop is not a substitute for a physical power disconnect.
