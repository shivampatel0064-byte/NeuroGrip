"""Single serialized command gateway for RehabFlex glove hardware.

All application-originated servo movement commands must pass through this
module. A process-wide lock prevents concurrent Django requests from
interleaving servo movements. Emergency stop intentionally bypasses that lock
so it can interrupt an in-progress movement.
"""
from __future__ import annotations

import json
import math
import threading
import time
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode
from urllib.request import urlopen

from django.conf import settings


class CommandError(RuntimeError):
    """Base error for rejected or unsuccessful hardware commands."""


class CommandManager:
    def __init__(self):
        self._movement_lock = threading.RLock()
        self._state_lock = threading.Lock()
        self._emergency_latched = False
        self._mirror_last_command_at = 0.0
        self._mirror_targets = {name: 90.0 for name in ("Thumb", "Index", "Middle", "Ring", "Little")}

    @property
    def base_url(self):
        return (getattr(settings, "NODEMCU_BASE_URL", "") or getattr(settings, "ESP32_BASE_URL", "")).rstrip("/")

    def _request(self, path, *, timeout=4):
        if not self.base_url:
            raise CommandError("NODEMCU_BASE_URL is not configured.")
        url = f"{self.base_url}{path}"
        try:
            with urlopen(url, timeout=timeout) as response:
                raw = response.read().decode("utf-8")
        except (HTTPError, URLError, OSError, TimeoutError) as exc:
            raise CommandError(f"Hardware request failed: {exc}") from exc
        try:
            data = json.loads(raw) if raw else {}
        except json.JSONDecodeError as exc:
            raise CommandError("NodeMCU returned invalid JSON.") from exc
        if isinstance(data, dict) and data.get("error"):
            raise CommandError(str(data["error"]))
        return data

    def status(self):
        """Read device health through the same sole ESP transport gateway."""
        if not self.base_url:
            raise CommandError("NODEMCU_BASE_URL is not configured.")
        return self._request("/health")

    def _validate(self, servo_id, angle, speed):
        try:
            servo_id, angle, speed = int(servo_id), int(angle), int(speed)
        except (TypeError, ValueError) as exc:
            raise ValueError("Servo ID, angle and speed must be integers.") from exc
        min_angle = int(getattr(settings, "SERVO_MIN_ANGLE", 0))
        max_angle = int(getattr(settings, "SERVO_MAX_ANGLE", 180))
        if servo_id not in range(1, 6):
            raise ValueError("Servo ID must be between 1 and 5.")
        if not min_angle <= angle <= max_angle:
            raise ValueError(f"Angle must be between {min_angle} and {max_angle} degrees.")
        if not 15 <= speed <= 100:
            raise ValueError("Speed must be between 15 and 100.")
        return servo_id, angle, speed

    def _assert_not_stopped(self):
        # Do not add a /health round-trip before every movement command.
        # The ESP8266 itself rejects movement while its emergency latch is set.
        # This keeps the real-time mirror path to one HTTP request per batch.
        with self._state_lock:
            if self._emergency_latched:
                raise CommandError("Emergency stop is active. Reset it before moving the servos.")

    def _wait_until_idle(self, *, timeout=None):
        timeout = float(timeout if timeout is not None else getattr(settings, "SERVO_MOVE_TIMEOUT", 20))
        deadline = time.monotonic() + timeout
        last_status = {}
        while time.monotonic() < deadline:
            last_status = self._request("/health", timeout=3)
            if last_status.get("emergency_stopped") is True:
                with self._state_lock:
                    self._emergency_latched = True
                raise CommandError("Movement was interrupted by emergency stop.")
            # Current RehabFlex ESP8266 firmware reports `moving`.
            # If older firmware omits it, return the accepted response rather
            # than pretending movement completion can be verified.
            if "moving" not in last_status:
                return {"completion_verified": False, "device_status": last_status}
            if last_status.get("moving") is False:
                return {"completion_verified": True, "device_status": last_status}
            time.sleep(0.12)
        raise CommandError("Timed out waiting for the servo movement to finish.")

    def send_servo(self, *, servo_id, angle, speed=30, wait=True):
        servo_id, angle, speed = self._validate(servo_id, angle, speed)
        # The lock serializes all normal movement commands from all Django views.
        with self._movement_lock:
            self._assert_not_stopped()
            query = urlencode({"id": servo_id, "angle": angle, "speed": speed})
            accepted = self._request(f"/servo?{query}")
            completion = self._wait_until_idle() if wait else {"completion_verified": False}
            return {
                "servo_id": servo_id,
                "angle": angle,
                "speed": speed,
                "accepted": accepted,
                **completion,
            }

    def send_batch(self, commands, *, wait=True):
        """Send a batch under one lock so another feature cannot interleave it."""
        if not isinstance(commands, (list, tuple)) or not commands:
            raise ValueError("At least one servo command is required.")
        validated = [
            self._validate(item.get("servo_id"), item.get("angle"), item.get("speed", 30))
            for item in commands if isinstance(item, dict)
        ]
        if len(validated) != len(commands):
            raise ValueError("Every command must be an object.")
        ids = [item[0] for item in validated]
        if len(ids) != len(set(ids)):
            raise ValueError("A batch cannot contain duplicate servo IDs.")

        results = []
        with self._movement_lock:
            self._assert_not_stopped()
            if len(validated) == 5 and set(ids) == {1, 2, 3, 4, 5}:
                # One firmware request applies all five targets atomically.
                params = {}
                for servo_id, angle, speed in validated:
                    params[f"id{servo_id}"] = servo_id
                    params[f"angle{servo_id}"] = angle
                    params[f"speed{servo_id}"] = speed
                accepted = self._request(f"/batch?{urlencode(params)}")
                results = [
                    {"servo_id": servo_id, "angle": angle, "speed": speed, "accepted": accepted}
                    for servo_id, angle, speed in validated
                ]
            else:
                # Partial batches remain serialized through the same gateway.
                for servo_id, angle, speed in validated:
                    query = urlencode({"id": servo_id, "angle": angle, "speed": speed})
                    accepted = self._request(f"/servo?{query}")
                    results.append({
                        "servo_id": servo_id,
                        "angle": angle,
                        "speed": speed,
                        "accepted": accepted,
                    })
            completion = self._wait_until_idle() if wait else {"completion_verified": False}
        for item in results:
            item.update(completion)
        return {"status": "completed" if wait else "accepted", "serialized": True, "coordinated": len(validated) == 5, "commands": results}

    def send_mirror_bends(self, bends, *, speed=30, min_interval=0.08, smoothing=0.0):
        """Map latest webcam finger bends to five servo targets with low command latency."""
        names = ("Thumb", "Index", "Middle", "Ring", "Little")
        if not isinstance(bends, dict) or set(bends) != set(names):
            raise ValueError("Mirror input must contain Thumb, Index, Middle, Ring and Little.")
        try:
            values = {name: float(bends[name]) for name in names}
        except (TypeError, ValueError) as exc:
            raise ValueError("Mirror bend values must be numeric angles from 0 to 180.") from exc
        if any(not math.isfinite(value) for value in values.values()):
            raise ValueError("Mirror bend values must be finite numbers.")
        values = {name: max(0.0, min(180.0, value)) for name, value in values.items()}

        now = time.monotonic()
        with self._state_lock:
            if now - self._mirror_last_command_at < min_interval:
                return {"status": "throttled", "sent": False}
            self._mirror_last_command_at = now
            low = int(getattr(settings, "SERVO_MIN_ANGLE", 0))
            high = int(getattr(settings, "SERVO_MAX_ANGLE", 180))
            commands = []
            for index, name in enumerate(names, start=1):
                raw_target = low + (values[name] / 180.0) * (high - low)
                previous = self._mirror_targets[name]
                alpha = max(0.0, min(1.0, float(smoothing)))
                target = previous + alpha * (raw_target - previous) if alpha else raw_target
                self._mirror_targets[name] = target
                commands.append({"servo_id": index, "angle": round(target), "speed": speed})

        result = self.send_batch(commands, wait=False)
        return {"status": "sent", "sent": True, "mapping": "prototype_only", **result}

    def home(self):
        with self._movement_lock:
            self._assert_not_stopped()
            accepted = self._request("/home")
            completion = self._wait_until_idle()
            return {"accepted": accepted, **completion}

    def emergency_stop(self):
        # Deliberately do NOT wait for the movement lock: stop must interrupt.
        result = self._request("/stop", timeout=2)
        with self._state_lock:
            self._emergency_latched = True
        return result

    def reset_emergency_stop(self):
        with self._movement_lock:
            result = self._request("/reset-stop", timeout=3)
            with self._state_lock:
                self._emergency_latched = False
            return result


# One manager instance is shared by all active Django hardware endpoints.
command_manager = CommandManager()
