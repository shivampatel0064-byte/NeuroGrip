
import cv2
import mediapipe as mp
import time
import math
from pathlib import Path

MODEL_PATH = Path(__file__).parent / "hand_landmarker.task"

if not MODEL_PATH.exists():
    raise FileNotFoundError(f"Model not found: {MODEL_PATH}")

BaseOptions = mp.tasks.BaseOptions
HandLandmarker = mp.tasks.vision.HandLandmarker
HandLandmarkerOptions = mp.tasks.vision.HandLandmarkerOptions
RunningMode = mp.tasks.vision.RunningMode

options = HandLandmarkerOptions(
    base_options=BaseOptions(
        model_asset_path=str(MODEL_PATH)
    ),
    running_mode=RunningMode.VIDEO,
    num_hands=1,
    min_hand_detection_confidence=0.5,
    min_hand_presence_confidence=0.5,
    min_tracking_confidence=0.5,
)

CONNECTIONS = [
    (0, 1), (1, 2), (2, 3), (3, 4),
    (0, 5), (5, 6), (6, 7), (7, 8),
    (5, 9), (9, 10), (10, 11), (11, 12),
    (9, 13), (13, 14), (14, 15), (15, 16),
    (13, 17), (17, 18), (18, 19), (19, 20),
    (0, 17)
]


def calculate_angle(a, b, c):
    """
    Calculate the angle ABC in degrees.
    B is the joint whose angle is measured.
    """
    ba = [a[0] - b[0], a[1] - b[1], a[2] - b[2]]
    bc = [c[0] - b[0], c[1] - b[1], c[2] - b[2]]

    dot = sum(ba[i] * bc[i] for i in range(3))

    mag_ba = math.sqrt(sum(v * v for v in ba))
    mag_bc = math.sqrt(sum(v * v for v in bc))

    if mag_ba == 0 or mag_bc == 0:
        return 0.0

    cosine  = dot / (mag_ba * mag_bc)
    cosine = max(-1.0, min(1.0, cosine))

    return math.degrees(math.acos(cosine))


def get_xyz(landmarks, index):
    point = landmarks[index]
    return (point.x, point.y, point.z)


def calculate_finger_bends(landmarks):
    """
    Estimate bend at the PIP joint of each long finger.
    A straight finger is approximately 0 degrees of bend.
    """
    fingers = {
        "Index": (5, 6, 7),
        "Middle": (9, 10, 11),
        "Ring": (13, 14, 15),
        "Little": (17, 18, 19),
    }

    bends = {}

    for name, (mcp, pip, dip) in fingers.items():
        joint_angle = calculate_angle(
            get_xyz(landmarks, mcp),
            get_xyz(landmarks, pip),
            get_xyz(landmarks, dip),
        )

        bend = 180.0 - joint_angle
        bends[name] = max(0.0, min(180.0, bend))

    # Approximate thumb joint bend.
    thumb_angle = calculate_angle(
        get_xyz(landmarks, 2),
        get_xyz(landmarks, 3),
        get_xyz(landmarks, 4),
    )

    bends["Thumb"] = max(0.0, min(180.0, 180.0 - thumb_angle))

    return bends


def draw_hand(frame, landmarks):
    height, width = frame.shape[:2]
    points = []

    for landmark in landmarks:
        x = int(landmark.x * width)
        y = int(landmark.y * height)
        points.append((x, y))

    for start, end in CONNECTIONS:
        cv2.line(
            frame,
            points[start],
            points[end],
            (0, 255, 0),
            2,
        )

    for index, (x, y) in enumerate(points):
        cv2.circle(frame, (x, y), 5, (0, 150, 255), -1)

        # These are permanent landmark IDs, not angles.
        if index in (4, 8, 12, 16, 20):
            cv2.putText(
                frame,
                str(index),
                (x + 5, y - 5),
                cv2.FONT_HERSHEY_SIMPLEX,
                0.45,
                (255, 255, 0),
                1,
            )

    return points


def main():
    cap = cv2.VideoCapture(0)

    if not cap.isOpened():
        raise RuntimeError(
            "Cannot open webcam. Check camera permissions or try index 1."
        )

    start_time = time.perf_counter()
    previous_time = start_time

    print("RehabFlex live finger tracking started.")
    print("Press Q to quit.")

    try:
        with HandLandmarker.create_from_options(options) as landmarker:
            while True:
                success, frame = cap.read()

                if not success:
                    print("Could not read webcam frame.")
                    break

                frame = cv2.flip(frame, 1)
                rgb = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)

                mp_image = mp.Image(
                    image_format=mp.ImageFormat.SRGB,
                    data=rgb,
                )

                timestamp_ms = int(
                    (time.perf_counter() - start_time) * 1000
                )

                result = landmarker.detect_for_video(
                    mp_image,
                    timestamp_ms,
                )

                if result.hand_landmarks:
                    landmarks = result.hand_landmarks[0]

                    draw_hand(frame, landmarks)
                    bends = calculate_finger_bends(landmarks)

                    cv2.putText(
                        frame,
                        "HAND DETECTED",
                        (10, 30),
                        cv2.FONT_HERSHEY_SIMPLEX,
                        0.8,
                        (0, 255, 0),
                        2,
                    )

                    # Display live estimated bend angles.
                    for row, (name, angle) in enumerate(bends.items()):
                        text = f"{name} bend: {angle:5.1f} deg"

                        cv2.putText(
                            frame,
                            text,
                            (10, 65 + row * 30),
                            cv2.FONT_HERSHEY_SIMPLEX,
                            0.65,
                            (255, 255, 0),
                            2,
                        )

                else:
                    cv2.putText(
                        frame,
                        "Show your hand to the camera",
                        (10, 35),
                        cv2.FONT_HERSHEY_SIMPLEX,
                        0.7,
                        (0, 0, 255),
                        2,
                    )

                now = time.perf_counter()
                elapsed = now - previous_time
                previous_time = now

                fps = 1.0 / elapsed if elapsed > 0 else 0.0

                cv2.putText(
                    frame,
                    f"FPS: {fps:.1f}",
                    (10, frame.shape[0] - 15),
                    cv2.FONT_HERSHEY_SIMPLEX,
                    0.6,
                    (255, 255, 0),
                    2,
                )

                # cv2.namedWindow("Rehab Flex - Live Finger Angles", cv2.WINDOW_NORMAL)
                # cv2.resizeWindow("Rehab Flex - Live Finger Angles", 800, 600)

                cv2.imshow("RehabFlex - Live Finger Angles", frame)

                if cv2.waitKey(1) & 0xFF == ord("q"):
                    break

    finally:
        cap.release()
        cv2.destroyAllWindows()

    print("Tracking stopped.")


if __name__ == "__main__":
    main()

