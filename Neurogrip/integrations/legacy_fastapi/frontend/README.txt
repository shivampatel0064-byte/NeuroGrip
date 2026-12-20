RehabFlex separated frontend files (archival UI)

Files:
- index.html: page structure
- style.css: styles/theme/responsive layout
- script.js: dashboard logic, legacy FastAPI prediction/chat and demo exercise UI

The legacy FastAPI backend retains only the demo prediction/chat endpoints. It no
longer has an ESP8266 address or a servo movement route. Any legacy frontend servo
controls call the Django Command Manager endpoints under /api/hardware/.

For those controls to work, host this UI on the authenticated Django origin and
sign in as a therapist/admin. Do not open it with file:// or run the legacy FastAPI
server as a hardware controller. Django is the single application-level hardware
gateway; the firmware remains the only low-level device interface.

Default legacy prediction API URL: http://127.0.0.1:8000
Ollama model expected by the legacy backend: llama3.2:3b
Synthetic model output is not clinical advice. Exercise targets are illustrative
and are not a validated treatment protocol.
