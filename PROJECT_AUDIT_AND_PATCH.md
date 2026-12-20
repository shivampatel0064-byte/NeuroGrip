# NeuroGrip / RehabFlex audit and patch notes

## Changes in this build

1. **Mirror no longer needs an active patient session.** The hand-mirror page is a standalone motor bench-test screen. Only authenticated therapist/admin accounts can enable motor commands; patient accounts retain visual-only mirror access.
2. **Mirror feed latency path reduced.** Browser sends the newest finger state at a 100 ms cadence and replaces stale queued frames. Django sends a single five-servo `/batch` request through `CommandManager`. The old 1 second browser throttle, 750 ms server throttle, and per-command `/health` preflight were removed from the mirror movement path.
3. **Command Manager remains the only Django hardware gateway.** Manual console, mirror feed, patient exercise-step endpoint, and the legacy frontend's Django hardware calls continue to route through `devices/command_manager.py`. The archived FastAPI service does not own motor endpoints.
4. **NodeMCU configuration name clarified.** `NODEMCU_BASE_URL` is now preferred; the old `ESP32_BASE_URL` environment variable remains a backward-compatible fallback.
5. **AI report history added for all roles.** Patient users see only their own reports/sessions; therapists see only their assigned patients; admins see system-wide reports. The page supports generating/regenerating a report for a completed session and viewing saved report history.
6. **Tests updated** for session-independent mirror control and the new mapping throttle/smoothing defaults.

## Important limits that are not software bugs

- **Zero latency is physically impossible.** Camera frame acquisition, MediaPipe inference, browser scheduling, HTTP, Wi-Fi, ESP8266 request handling, and servo mechanics all add delay. This build targets a 100 ms command cadence, not guaranteed 0 ms end-to-end latency. Real measured latency depends on the laptop, Wi-Fi, router, NodeMCU load, and servo.
- **Servo speed semantics:** the current firmware treats 15 as fastest and 100 as slowest (approximately 10–60 ms per degree). A 180-degree move can therefore take several seconds. This is why selecting `15` does not mean instant movement.
- **0–180 is a software command range, not a guarantee of safe physical travel.** Servo models, horns, linkages and mechanical stops vary. Calibrate each motor unloaded before repeated endpoint commands. Keep a physical power disconnect accessible. The emergency-stop API is not a physical power cut.
- **The ML model predicts an exercise-category label, not five servo angles.** The included training CSV identifies itself as synthetic demo data. There is no validated mapping in the project from each predicted category to five servo targets, speed, direction, or movement sequence. Automatically inventing such a mapping could drive the motors incorrectly. This patch does not fabricate a clinical ML-to-motor policy. A clinician-reviewed, explicit profile mapping is still required before ML predictions can trigger movement.
- **Ollama reports only summarize data actually stored for a completed session.** With no glove/sensors connected, sensor-derived force/EMG/ROM fields may be missing; the report page will show that limitation rather than invent measurements. Reports are AI-generated drafts, not diagnoses.
- The firmware sketch in the source tree contains placeholder Wi-Fi credentials. Do not reflash it unless those values are configured. The currently flashed working firmware was not altered by this patch.

## Setup

1. Extract this project and enter `one_life/`.
2. Copy `.env.example` to `.env` and set at least:
   - `DJANGO_SECRET_KEY` to a fresh random secret
   - `NODEMCU_BASE_URL=http://<your-NodeMCU-IP>`
   - `OLLAMA_BASE_URL=http://127.0.0.1:11434`
   - `OLLAMA_MODEL` to a model installed in your Ollama instance
3. Install `requirements.txt` in a compatible Python environment.
4. Run `python manage.py migrate` and `python manage.py check`.
5. Start Django and open **Hand Mirror** as a therapist/admin. Start camera, enable mirror motor test, then show one hand to the webcam.
6. If the emergency stop is latched, inspect the motor setup and use the Hardware Console's Reset Stop action before sending movement again.

## Verification status

- Python source syntax compilation: passed for changed Python files.
- JavaScript syntax check (`node --check`): passed for the updated hand-mirror script.
- Full Django test suite and live hardware/Ollama integration tests: **not run in this build environment** because Django is not installed here and the user's NodeMCU/Ollama services are not accessible from this workspace. Do not interpret syntax checks as proof of physical operation.

## Secrets and local data

The outgoing project archive deliberately excludes `.env` and `.venv`. Keep your existing `.env` privately and copy the values you need into a fresh `.env`; never share it. The SQLite database is preserved in this archive if one was present in the uploaded project.
