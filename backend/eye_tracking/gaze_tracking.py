
import cv2
import mediapipe as mp
import time

from mediapipe.tasks import python
from mediapipe.tasks.python import vision

MODEL_PATH = "eye_tracking/face_landmarker.task"

base_options = python.BaseOptions(
    model_asset_path=MODEL_PATH
)

options = vision.FaceLandmarkerOptions(
    base_options=base_options,
    running_mode=vision.RunningMode.VIDEO,
    num_faces=1
)

detector = vision.FaceLandmarker.create_from_options(options)

camera = cv2.VideoCapture(0, cv2.CAP_DSHOW)

# Iris landmark groups
LEFT_IRIS = [468, 469, 470, 471, 472]
RIGHT_IRIS = [473, 474, 475, 476, 477]

# Approximate eye corners and vertical boundaries
LEFT_EYE = [33, 133, 159, 145]
RIGHT_EYE = [362, 263, 386, 374]


def get_gaze_ratio(landmarks, iris_indices, eye_indices):
    iris_x = sum(landmarks[i].x for i in iris_indices) / len(iris_indices)
    iris_y = sum(landmarks[i].y for i in iris_indices) / len(iris_indices)

    corner1 = landmarks[eye_indices[0]]
    corner2 = landmarks[eye_indices[1]]
    top = landmarks[eye_indices[2]]
    bottom = landmarks[eye_indices[3]]

    min_x = min(corner1.x, corner2.x)
    max_x = max(corner1.x, corner2.x)
    min_y = min(top.y, bottom.y)
    max_y = max(top.y, bottom.y)

    horizontal = (iris_x - min_x) / max(max_x - min_x, 0.001)
    vertical = (iris_y - min_y) / max(max_y - min_y, 0.001)

    return horizontal, vertical


if not camera.isOpened():
    print("Camera unavailable")
    detector.close()
    exit()

print("Gaze tracking started. Press Q to exit.")

while True:
    success, frame = camera.read()

    if not success:
        break

    rgb = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)

    image = mp.Image(
        image_format=mp.ImageFormat.SRGB,
        data=rgb
    )

    timestamp = time.monotonic_ns() // 1_000_000

    result = detector.detect_for_video(image, timestamp)

    if result.face_landmarks:
        landmarks = result.face_landmarks[0]

        left_x, left_y = get_gaze_ratio(
            landmarks, LEFT_IRIS, LEFT_EYE
        )

        right_x, right_y = get_gaze_ratio(
            landmarks, RIGHT_IRIS, RIGHT_EYE
        )

        gaze_x = (left_x + right_x) / 2
        gaze_y = (left_y + right_y) / 2

        # Initial rough direction estimates
        if gaze_x < 0.40:
            horizontal = "LEFT"
        elif gaze_x > 0.60:
            horizontal = "RIGHT"
        else:
            horizontal = "CENTRE"

        if gaze_y < 0.35:
            vertical = "UP"
        elif gaze_y > 0.65:
            vertical = "DOWN"
        else:
            vertical = "CENTRE"

        cv2.putText(
            frame,
            f"Horizontal: {horizontal}",
            (20, 40),
            cv2.FONT_HERSHEY_SIMPLEX,
            0.7,
            (0, 255, 0),
            2
        )

        cv2.putText(
            frame,
            f"Vertical: {vertical}",
            (20, 75),
            cv2.FONT_HERSHEY_SIMPLEX,
            0.7,
            (0, 255, 0),
            2
        )

        cv2.putText(
            frame,
            f"X: {gaze_x:.2f}  Y: {gaze_y:.2f}",
            (20, 110),
            cv2.FONT_HERSHEY_SIMPLEX,
            0.7,
            (255, 255, 0),
            2
        )

    cv2.imshow("CAREBRIDGE - Gaze Tracking", frame)

    if cv2.waitKey(1) & 0xFF == ord("q"):
        break

camera.release()
detector.close()
cv2.destroyAllWindows()
