# RehabFlex Unified

One Django application for the RehabFlex rehabilitation-glove system. It combines the role-based dashboard from `rehab2`, the supplied ML model/dataset from `rehabflex`, and the MediaPipe hand-tracking/ESP32 work from `rehabflex_mirror`.

## Integrated features

| Capability | Unified location | Source |
| --- | --- | --- |
| Patient, therapist and admin dashboards | `accounts/`, `therapy/`, `templates/` | `rehab2` |
| Role-based authentication and permissions | `accounts/` | `rehab2` |
| Exercises, plans, sessions, reports and device ingestion | `therapy/`, `devices/` | `rehab2` |
| Actual synthetic-demo model and training CSV | `ml_models/`, `data/`, `therapy/ml.py` | `rehab2` / `rehabflex` |
| ESP8266/ESP32 status and centralized servo command bridge | `devices/command_manager.py`, `devices/services.py`, `devices/views.py` | unified command path |
| Camera hand tracking and upload bridge | `integrations/camera/` | `rehabflex_mirror` |
| Original standalone FastAPI/UI code | `integrations/legacy_fastapi/` | `rehabflex` |

The original projects are not modified. `integrations/legacy_fastapi` is retained for traceability, but is not a second server to run alongside Django.

## Quick start (Windows)

1. Extract the ZIP to a normal writable folder.
2. Double-click `run_demo.bat`.
3. Open http://127.0.0.1:8000.

The script creates a virtual environment, installs packages, runs migrations, loads demo data only when the database is new, and starts Django. It fixes the previous `no such table: accounts_user` error by always running migrations before the server starts.

Demo logins (all password `demo12345`):

- `patient1` — patient
- `therapist1` — therapist
- `admin1` — administrator

### Manual start

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
Copy-Item .env.example .env
python manage.py migrate
python manage.py seed_demo
python manage.py runserver
```

## Database

SQLite (`db.sqlite3`) is the safe default: no database credentials are required. Migrations for `accounts`, `therapy` and `devices` are included. Existing data is preserved when using `migrate`; do **not** delete `db.sqlite3` unless you deliberately want a new demo database.

For PostgreSQL/Supabase, copy `.env.example` to `.env`, set all `DB_*` variables, then run `python manage.py migrate`. Back up your real database first.

## APIs

- `POST /api/readings/` — device ingestion; `X-API-Key` required.
- `GET /api/sessions/<id>/readings/` — authorized live-chart data.
- `GET /api/hardware/status/` — therapist/admin ESP32 status.
- `POST /api/hardware/servo/` — therapist/admin single-servo command JSON: `{"servo_id": 1, "angle": 90, "speed": 30}`.
- `POST /api/hardware/servos/` — coordinated five-servo batch JSON: `{"commands": [{"servo_id": 1, "angle": 95, "speed": 30}, ...]}`.
- `POST /api/hardware/home/`, `/api/hardware/stop/`, `/api/hardware/reset-stop/` — home and clinician emergency-stop controls.
- `POST /api/sessions/<id>/exercise-step/` — patient session open/close cycle, only for an active therapist-assigned plan.
- `POST /api/sessions/<id>/emergency-stop/` — lets the owner stop their active session immediately.
- `POST /api/mirror/assist/` — explicit clinician-only MediaPipe assist for an active assigned session.
- `POST /api/mirror/assist-stop/` — latch stop if the mirror loses hand tracking.
- `POST /api/assistant/` — optional local Ollama chat proxy.

The dashboard remains usable with no ESP32 and no Ollama. Hardware commands return an honest `503` error when `ESP32_BASE_URL` is absent or unreachable.

## Hardware and camera

Configure `ESP32_BASE_URL` in `.env` to the NodeMCU/ESP8266 address (for example `http://192.168.137.40`). Firmware must expose `/health`, `/servo?id=&angle=&speed=`, `/batch?...`, `/home`, `/stop` and `/reset-stop`. All application-originated servo movement requests pass through `devices/command_manager.py`: a process-wide lock serializes commands, five-servo batches use one atomic firmware `/batch` request, and the manager polls `/health` for movement completion when the firmware reports `moving`. Patient session controls require an active therapist-assigned plan; MediaPipe assist requires explicit clinician opt-in; ML output never directly moves the glove. The emergency-stop request bypasses the movement lock so it can interrupt a move. The firmware `speed` value is a delay in ms/degree: 15 is faster and 100 is slower. The prototype software command range defaults to 0°–180° (`SERVO_MIN_ANGLE` and `SERVO_MAX_ANGLE` in `.env`). This does not guarantee the glove linkage can safely travel the full range; calibrate each finger with no hand attached and reduce the limits if needed. Use **Glove Controls** after signing in as a therapist or administrator. This in-memory lock is intended for the local single-process Django deployment; a multi-worker production deployment should replace it with a shared queue/lock service.

For a camera-connected computer, see `integrations/README.md`. The MediaPipe camera bridge is optional and cannot be fully tested without that computer, camera permissions and hardware/API credentials. The browser mirror can request smoothed prototype servo targets only when a therapist/admin explicitly enables assist for an active assigned session.

## ML model

`ml_models/rehabflex_model.pkl` and `data/rehabflex_demo_data.csv` are the supplied model/data. The app preserves the model's required feature mapping and uses safety overrides for contraindication, missing clinician clearance and severe pain. The dataset is synthetic; the model is not clinical validation and never automatically assigns treatment.

Run `python manage.py evaluate_model` to evaluate it against the included demo CSV. That result is not a clinical performance claim.

## Verification

Run after installing dependencies:

```powershell
python manage.py check
python manage.py migrate
python manage.py test
python manage.py evaluate_model
```

The automated tests cover role access, dashboard rendering, session/device data flow, CSV reports, uploads, migration-backed models and ML safety rules. ESP32, Ollama and webcam verification require the external services/devices and are not faked by tests.

## Known limits

- The ESP32 firmware itself was not supplied, so its endpoint contract is kept compatible with the supplied FastAPI code but needs real-device testing.
- The original camera tracker measures bends locally; it needs the optional packages and a webcam to stream data.
- This is a demo/research system. Before real clinical use, configure HTTPS, production secrets, audit trails, backups, consent/privacy controls and a clinically validated workflow.
