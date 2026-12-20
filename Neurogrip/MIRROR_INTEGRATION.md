# RehabFlex Mirror Integration

## What was integrated
- Added a logged-in Django page at `/mirror/` named `hand_mirror`.
- Added a Hand Mirror navigation link for patient, therapist, and admin roles.
- Added a browser webcam preview with horizontal mirror effect.
- Added MediaPipe Tasks Vision hand landmark detection in the browser.
- Added five live estimated finger-bend angle readouts and an FPS indicator.
- Added optional clinician-only mirror assist, explicitly enabled per active therapist-assigned session.
- Mirror-derived targets are smoothed and routed through `devices.command_manager`; the browser never connects directly to the ESP8266.
- Copied the original `hand_landmarker.task` model into `static/models/hand_landmarker.task`.
- Preserved the original Python camera tracker and API bridge under `integrations/camera/`.

## Important source comparison
The uploaded `rehabflex_mirror` archive contained a nested ZIP. Its `hand_tracking.py`, `api_server.py`, and `test_api.py` were byte-for-byte identical to the versions already present in `integrations/camera/` in the unified project. Those files were therefore preserved rather than duplicated or overwritten.

## How to use
1. Start the Django application.
2. Sign in with a patient, therapist, or admin account.
3. Open **Hand Mirror** from the left navigation, or visit `/mirror/`.
4. Click **Start camera** and allow browser camera permission.
5. Keep one hand visible. The page displays landmarks and estimated bend angles.
6. For a patient account, the mirror is visual-only. A therapist/admin can select an active assigned session and explicitly enable prototype servo assist. Turning the toggle off stops new targets; stopping the camera or losing hand tracking for more than 1.2 seconds requests a latched emergency stop.
7. Click **Stop** to release the webcam. A latched stop must be reset by a clinician/admin after inspecting the mechanism.

## Runtime requirements
- Browser camera access works on `localhost` or a secure HTTPS origin.
- The page loads the MediaPipe Tasks Vision JavaScript/WASM runtime from jsDelivr, so internet access is required for that library.
- The hand landmark model itself is served locally from Django static files.
- The mirror does not yet persist the individual MediaPipe frame measurements as patient sensor records. Its optional assist mode sends smoothed demo servo targets through the Django Command Manager; it is not a clinically calibrated movement controller.

## Validation performed
- Python source compilation: passed (`compileall`).
- JavaScript syntax check: passed (`node --check`).
- Full Django runtime checks and browser webcam tests were not run in this environment because Django is not installed here and no physical webcam is available.
