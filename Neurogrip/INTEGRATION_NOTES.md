# Integration Notes

## Decisions

- **Django base:** `rehab2` was selected because it has the most complete data model, migrations, role separation, dashboard templates and tests.
- **ML:** the supplied `rehabflex_model.pkl` and `rehabflex_demo_data.csv` already match the `rehab2` assessment feature mapping, so these are the active model assets. The separate FastAPI joblib model is preserved under `integrations/legacy_fastapi` rather than loaded twice.
- **ESP32:** all app-originated servo movement is routed through Django `devices.command_manager`. The legacy FastAPI direct ESP route and hard-coded IP have been removed. Patient session controls require an active therapist-assigned plan; MediaPipe assist is clinician-only and opt-in.
- **Camera tracker:** original MediaPipe files remain unchanged in `integrations/camera`; `stream_to_django.py` provides an explicit optional bridge to the existing device-ingestion API.
- **Database:** the original project had an invalid default PostgreSQL branch. The unified build uses SQLite by default and only switches to PostgreSQL when `DB_HOST` is explicitly configured.

## Preserved legacy files

The standalone FastAPI backend, dashboard UI and original training helper scripts are preserved in `integrations/legacy_fastapi`. They are reference material only, because running a parallel FastAPI server would duplicate routes, ML loading and ESP32 configuration.


## Centralized servo command manager

All active Django servo movement requests are routed through `devices/command_manager.py`. The manager validates servo ID, angle and speed; serializes movement requests; processes a multi-servo batch without interleaving; polls `/health` until the ESP8266 reports idle; and exposes home, emergency-stop and reset operations. The emergency-stop call deliberately bypasses the movement lock. The firmware and Django command manager accept the prototype range 0-180 degrees. This is only a software allowance: calibrate each SG90/linkage off-hand and reduce SERVO_MIN_ANGLE/SERVO_MAX_ANGLE if any finger binds or a servo stalls. The retained `integrations/legacy_fastapi/` folder is archival and is not mounted by the active Django URL configuration.
