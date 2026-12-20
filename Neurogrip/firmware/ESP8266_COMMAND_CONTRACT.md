# RehabFlex ESP8266 command contract

The active Django app sends all servo movement requests through
`devices/command_manager.py`. The NodeMCU firmware must expose these HTTP routes:

| Method | Route | Purpose |
| --- | --- | --- |
| GET | `/health` | JSON status including `status`, `board`, `wifi_connected`, `moving`, `emergency_stopped`, and five current servo angles |
| GET | `/servo?id=1&angle=95&speed=30` | Set one servo target; IDs are 1-5 |
| GET | `/batch?id1=1&angle1=95&speed1=30&...&id5=5&angle5=95&speed5=30` | Validate and apply all five servo targets atomically |
| GET | `/home` | Set all five servos to the calibrated home position |
| GET | `/stop` | Immediately stop the current movement and latch emergency stop |
| GET | `/reset-stop` | Clear the emergency-stop latch; does not move the servos |

The included reference firmware reports `moving` from `/health`, supports the atomic
`/batch` route, and accepts the prototype software command range of 0 to 180 degrees.
Django uses the same defaults (`SERVO_MIN_ANGLE=0`, `SERVO_MAX_ANGLE=180`). This is
not proof that the glove linkage can safely travel the full range: calibrate each
SG90 and linkage on a bench with no hand attached, then narrow the limits if needed.

## Django configuration

In the local `.env` file (not committed to source control), set:

```env
ESP32_BASE_URL=http://<current-nodeMCU-ip>
SERVO_MIN_ANGLE=0
SERVO_MAX_ANGLE=180
SERVO_MOVE_TIMEOUT=20
SERVO_OPEN_ANGLE=82
SERVO_CLOSE_ANGLE=98
```

The setting name `ESP32_BASE_URL` is retained for backward compatibility; it
also points to an ESP8266/NodeMCU HTTP server.

## Serialization and safety notes

- The manual single-servo endpoint and multi-servo batch endpoint both use the
  same in-process command manager lock.
- A five-servo batch is sent to the firmware as one `/batch` request. The firmware
  validates all five targets before applying any of them, so they begin together.
- The manager polls `/health` and waits for `moving=false` before releasing the
  movement lock, when that field is available.
- `speed` is a per-servo delay in milliseconds per degree: 15 is faster and 100 is slower.
- Emergency stop intentionally bypasses the movement lock to interrupt an
  active move. It is a software stop, not a substitute for a physical power
  disconnect.
- The lock is process-local. If Django is later deployed with multiple worker
  processes or multiple servers, replace it with a shared queue/lock service.

Prototype angle allowance: 0-180 degrees. This is not a verified mechanical travel range. Calibrate each SG90 and linkage unloaded; narrow Django limits if binding or stalling occurs.
