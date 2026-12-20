# RehabFlex centralized servo command manager

## What changed

- `devices/command_manager.py` is now the single movement-command gateway for the active Django application.
- The single-servo API and the five-servo batch API both route through this manager.
- A five-servo batch is held under one lock and sent as one firmware `/batch` request, so all five targets are validated and applied together.
- The manager validates IDs, speed and the 0-180 degree prototype command range. The patient demo cycle keeps conservative configurable defaults of 82°/98°; these are separate from the full command range.
- When `/health` reports `moving`, the manager waits for `moving=false` before releasing the movement lock.
- Home, emergency stop and emergency-stop reset routes are included. Emergency stop bypasses the movement lock to interrupt an active move.
- The therapist/admin Hardware Console now sends one batch request and includes Home, Emergency Stop and Reset controls.
- The existing Ollama `SessionReport` backend work from the current chat is retained in this refreshed archive. Report display pages are not part of this command-manager change.
- Patient session controls, exercise simulation, MediaPipe assist, ML plan approval and the legacy FastAPI bridge are all routed through the same manager-backed Django APIs.
- The legacy FastAPI direct ESP endpoint and hard-coded IP were removed. Its frontend maps demo and manual targets into 0°–180° and calls Django's gateway.
- A five-servo batch uses one firmware `/batch` request and applies all targets atomically; the reference firmware now supports per-servo speed delays.

## Files changed or added

- Added `devices/command_manager.py`
- Updated `devices/services.py` to delegate legacy servo calls to the manager
- Updated `devices/views.py` and `devices/urls.py` with centralized single, batch, home, stop and reset endpoints
- Updated `templates/devices/hardware_console.html`, `templates/patient/session.html` and `templates/devices/hand_mirror.html`
- Updated `templates/therapist/patient_detail.html` to require explicit clinician approval before creating an ML-suggested plan
- Updated `static/js/hand-mirror.js` and `integrations/legacy_fastapi/frontend/script.js` so browser movement triggers call Django APIs only
- Removed the legacy FastAPI hard-coded ESP IP and direct `/esp32/servo` route
- Updated `rehab_project/settings.py` and `.env.example` with servo calibration limits, open/close targets and movement timeout
- Updated `devices/tests.py` and `therapy/tests.py` with central-routing and authorization tests
- Added `firmware/RehabFlex_ESP8266/RehabFlex_ESP8266.ino` and `firmware/ESP8266_COMMAND_CONTRACT.md`
- Added `therapy/SessionReport`, its migration and `therapy/session_analysis.py` to preserve the session-analysis backend work already performed in this conversation

## Apply to an existing Windows project safely

1. Stop Django with Ctrl+C.
2. Back up the entire current project folder, especially `.env`, `db.sqlite3`, and `media/`.
3. Extract this archive into a **new folder** first; do not overwrite your working folder blindly.
4. Copy your current `.env`, `db.sqlite3`, and `media/` into the extracted project if you want to keep your current local configuration, database records and uploads.
5. In the copied `.env`, keep your current NodeMCU address, for example `ESP32_BASE_URL=http://192.168.137.40`. Do not use the example IP unless that is still the device's current address.
6. Open `firmware/RehabFlex_ESP8266/RehabFlex_ESP8266.ino` in Arduino IDE. Set your Wi-Fi SSID/password, select the NodeMCU ESP8266 board and correct port, then compile and upload this firmware. Confirm the IP printed in Serial Monitor and use that current address in `.env`. This new sketch is required for the atomic `/batch` endpoint.
7. Activate the project's virtual environment and run:

   ```powershell
   python manage.py migrate
   python manage.py check
   python manage.py test
   python manage.py runserver
   ```

8. Sign in as a therapist/admin and open `/hardware/`. First test all five servos with the glove off-hand and a physical power disconnect within reach.

## API routes

- `GET /api/hardware/status/` — device status (existing route)
- `POST /api/hardware/servo/` — one servo: `{"servo_id":1,"angle":95,"speed":30}`
- `POST /api/hardware/servos/` — coordinated five-servo batch: `{"commands":[{"servo_id":1,"angle":95,"speed":30}, ...]}`
- `POST /api/hardware/home/` — calibrated home position
- `POST /api/hardware/stop/` — emergency stop
- `POST /api/hardware/reset-stop/` — reset stop latch
- `POST /api/sessions/<id>/exercise-step/` — patient open/close demo cycle for an active assigned plan
- `POST /api/sessions/<id>/emergency-stop/` — patient-owned session stop
- `POST /api/mirror/assist/` — clinician-only MediaPipe assist
- `POST /api/mirror/assist-stop/` — mirror tracking-loss stop

## Limits

The command lock is process-local and is appropriate for the current local single-process Django runserver setup. If the app is later run with multiple worker processes or multiple servers, replace it with a shared queue/lock (for example Redis-backed). The firmware emergency stop is software-level only; it does not replace a physical power disconnect. The software accepts 0-180 degrees for prototype testing. This is not proof that the glove linkage can safely travel the full range: calibrate each SG90 and linkage off-hand, and configure narrower limits if any mechanism binds.


## Project-wide command routing (this edition)

All app-level servo movement entry points are now routed through the same
`devices.command_manager.command_manager` singleton:

- Patient Dashboard → active patient session → `/api/sessions/<id>/exercise-step/`.
  Hardware is enabled only when the session belongs to an active therapist-assigned
  exercise plan. The patient must explicitly click **Run one assisted cycle**.
- Legacy exercise simulation → Django `/api/hardware/servos/` coordinated batch.
  Its FastAPI backend no longer contains a hard-coded ESP address or direct servo route.
- MediaPipe mirror → `/api/mirror/assist/`, with an explicit clinician-only toggle,
  active assigned session, server-side validation, smoothing and rate limiting.
- ML assessment → therapist must explicitly check the clinician approval box and
  create an active plan. Prediction itself never sends a hardware command.
- Hardware Console → the existing single/batch/home/stop APIs.

The manager now sends all five target angles in one `/batch` request and then
waits for the firmware to report idle. This requires the included firmware with
its atomic `/batch` handler and non-blocking per-servo target loop to be installed. The Python lock is process-local; a
multi-worker deployment needs a shared queue/lock (for example Redis).

## Important prototype limits

- The global software command window is 0°–180°. Patient demo open/close defaults remain 82°/98° so the session does not automatically sweep the full servo travel. Configure those targets only after unloaded mechanical calibration.
- MediaPipe bend-to-servo mapping is illustrative only and not clinically calibrated.
- ML uses demo/synthetic data. It does not diagnose or prescribe.
- Always test with the glove off-hand, low load, and a physical power disconnect
  within reach. Software emergency stop is not a replacement for power isolation.
