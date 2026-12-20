"""Stream camera-derived bend data to a RehabFlex session.

This wraps the original `hand_tracking.py` algorithm; it does not fabricate
readings. Start an open patient session first, then use the assigned glove API
key. Requires the optional requirements-hardware.txt packages and a webcam.
"""
import argparse
import json
import time
from datetime import datetime, timezone
from urllib.error import URLError
from urllib.request import Request, urlopen

import cv2
import mediapipe as mp

from hand_tracking import HandLandmarker, calculate_finger_bends, draw_hand, options


def send_reading(url, api_key, session_id, bends):
    # The database schema has one finger-angle field. Preserve the five actual
    # bends as an average while the original live tracker continues to show each.
    payload = {
        "session_id": session_id,
        "readings": [{
            "timestamp": datetime.now(timezone.utc).isoformat(),
            "finger_angle": round(sum(bends.values()) / len(bends), 2),
        }],
    }
    req = Request(
        url,
        data=json.dumps(payload).encode("utf-8"),
        headers={"Content-Type": "application/json", "X-API-Key": api_key},
        method="POST",
    )
    with urlopen(req, timeout=5) as response:
        return json.loads(response.read().decode("utf-8"))


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--api-key", required=True, help="Device API key from the admin Devices page")
    parser.add_argument("--session-id", type=int, required=True, help="Open patient session ID")
    parser.add_argument("--url", default="http://127.0.0.1:8000/api/readings/")
    parser.add_argument("--interval", type=float, default=1.0, help="Minimum seconds between uploads")
    args = parser.parse_args()

    camera = cv2.VideoCapture(0)
    if not camera.isOpened():
        raise RuntimeError("Cannot open webcam. Check camera permissions or camera index.")
    last_upload = 0.0
    start = time.perf_counter()
    try:
        with HandLandmarker.create_from_options(options) as tracker:
            while True:
                ok, frame = camera.read()
                if not ok:
                    raise RuntimeError("Could not read a webcam frame.")
                frame = cv2.flip(frame, 1)
                image = mp.Image(image_format=mp.ImageFormat.SRGB, data=cv2.cvtColor(frame, cv2.COLOR_BGR2RGB))
                result = tracker.detect_for_video(image, int((time.perf_counter() - start) * 1000))
                if result.hand_landmarks:
                    landmarks = result.hand_landmarks[0]
                    draw_hand(frame, landmarks)
                    bends = calculate_finger_bends(landmarks)
                    if time.monotonic() - last_upload >= args.interval:
                        try:
                            send_reading(args.url, args.api_key, args.session_id, bends)
                            last_upload = time.monotonic()
                            message = "sent"
                        except (URLError, OSError, ValueError) as exc:
                            message = f"upload error: {exc}"
                    else:
                        message = "tracking"
                    cv2.putText(frame, message, (10, 30), cv2.FONT_HERSHEY_SIMPLEX, 0.7, (0, 255, 0), 2)
                else:
                    cv2.putText(frame, "Show your hand to the camera", (10, 30), cv2.FONT_HERSHEY_SIMPLEX, 0.7, (0, 0, 255), 2)
                cv2.imshow("RehabFlex camera bridge (Q to quit)", frame)
                if cv2.waitKey(1) & 0xFF == ord("q"):
                    break
    finally:
        camera.release()
        cv2.destroyAllWindows()


if __name__ == "__main__":
    main()
