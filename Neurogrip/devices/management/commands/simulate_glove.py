"""Fake glove: streams synthetic readings to the API so you can demo without hardware.

Usage:
  python manage.py simulate_glove --api-key <KEY> --session-id <ID> --seconds 60
"""
import json
import math
import random
import time
import urllib.error
import urllib.request
from datetime import datetime, timezone

from django.core.management.base import BaseCommand, CommandError


class Command(BaseCommand):
    help = "Send simulated glove sensor readings to the ingestion API."

    def add_arguments(self, parser):
        parser.add_argument("--api-key", required=True)
        parser.add_argument("--session-id", type=int, required=True)
        parser.add_argument("--url", default="http://127.0.0.1:8000/api/readings/")
        parser.add_argument("--seconds", type=int, default=60)
        parser.add_argument("--rate", type=int, default=10, help="samples per second")

    def handle(self, *args, **o):
        t0 = time.time()
        sent = 0
        while time.time() - t0 < o["seconds"]:
            batch = []
            for _ in range(o["rate"]):
                t = time.time() - t0
                phase = (math.sin(t * 1.2) + 1) / 2  # one flex/extend cycle every ~5 s
                batch.append({
                    "timestamp": datetime.now(timezone.utc).isoformat(),
                    "finger_angle": round(10 + 70 * phase + random.uniform(-2, 2), 2),
                    "grip_force": round(2 + 18 * phase + random.uniform(-0.5, 0.5), 2),
                    "emg": round(0.05 + 0.6 * phase + random.uniform(-0.03, 0.03), 3),
                })
            req = urllib.request.Request(
                o["url"],
                data=json.dumps({"session_id": o["session_id"], "readings": batch, "battery": 80}).encode(),
                headers={"Content-Type": "application/json", "X-API-Key": o["api_key"]},
                method="POST",
            )
            try:
                with urllib.request.urlopen(req, timeout=5) as resp:
                    sent += json.load(resp)["saved"]
            except urllib.error.HTTPError as e:
                raise CommandError(f"Server said {e.code}: {e.read().decode()}")
            except urllib.error.URLError as e:
                raise CommandError(f"Could not reach server: {e}")
            self.stdout.write(f"sent {sent} readings", ending="\r")
            time.sleep(1)
        self.stdout.write(self.style.SUCCESS(f"\nDone. {sent} readings sent."))
