
import cv2
import mediapipe as mp
import numpy as np
import json
import time

from mediapipe.tasks import python
from mediapipe.tasks.python import vision


# ==========================================
# 1. LOAD CALIBRATION DATA
# ==========================================

MODEL_PATH = "eye_tracking/face_landmarker.task"
CALIBRATION_PATH = "eye_tracking/calibration_data.json"

with open(CALIBRATION_PATH, "r") as file:
    calibration_data = json.load(file)

coefficients = np.array(
    calibration_data["coefficients"],
    dtype=float
)

print("Calibration data loaded successfully!")


# ==========================================
# 2. EYE LANDMARK INDEXES
# ==========================================

LEFT_IRIS = [468, 469, 470, 471, 472]
RIGHT_IRIS = [473, 474, 475, 476, 477]

LEFT_EYE = [33, 133, 159, 145]
RIGHT_EYE = [362, 263, 386, 374]


# ==========================================
# 3. EXTRACT EYE FEATURES
# ==========================================

def get_eye_features(landmarks, iris_indices, eye_indices):

    iris_x = np.mean([
        landmarks[i].x for i in iris_indices
    ])

    iris_y = np.mean([
        landmarks[i].y for i in iris_indices
    ])

    corner1 = landmarks[eye_indices[0]]
    corner2 = landmarks[eye_indices[1]]

    top = landmarks[eye_indices[2]]
    bottom = landmarks[eye_indices[3]]

    min_x = min(corner1.x, corner2.x)
    max_x = max(corner1.x, corner2.x)

    min_y = min(top.y, bottom.y)
    max_y = max(top.y, bottom.y)

    horizontal = (
        (iris_x - min_x) /
        max(max_x - min_x, 0.001)
    )

    vertical = (
        (iris_y - min_y) /
        max(max_y - min_y, 0.001)
    )

    return horizontal, vertical


def extract_features(landmarks):

    lx, ly = get_eye_features(
        landmarks, LEFT_IRIS, LEFT_EYE
    )

    rx, ry = get_eye_features(
        landmarks, RIGHT_IRIS, RIGHT_EYE
    )

    horizontal = (lx + rx) / 2
    vertical = (ly + ry) / 2

    return horizontal, vertical


# ==========================================
# 4. INITIALIZE MEDIAPIPE
# ==========================================

base_options = python.BaseOptions(
    model_asset_path=MODEL_PATH
)

options = vision.FaceLandmarkerOptions(
    base_options=base_options,
    running_mode=vision.RunningMode.VIDEO,
    num_faces=1
)

detector = vision.FaceLandmarker.create_from_options(
    options
)


# ==========================================
# 5. START WEBCAM
# ==========================================

camera = cv2.VideoCapture(0, cv2.CAP_DSHOW)

camera.set(cv2.CAP_PROP_FRAME_WIDTH, 640)
camera.set(cv2.CAP_PROP_FRAME_HEIGHT, 480)

if not camera.isOpened():

    print("Camera unavailable!")
    detector.close()
    raise SystemExit


# ==========================================
# 6. SCREEN CONFIGURATION
# ==========================================

WIDTH = 1280
HEIGHT = 720

cv2.namedWindow(
    "CAREBRIDGE Gaze Tracking",
    cv2.WINDOW_NORMAL
)

cv2.setWindowProperty(
    "CAREBRIDGE Gaze Tracking",
    cv2.WND_PROP_FULLSCREEN,
    cv2.WINDOW_FULLSCREEN
)


# Cursor smoothing
smooth_x = 0.5
smooth_y = 0.5

alpha = 0.25


print("\nCAREBRIDGE Gaze Tracking Started")
print("Look at different parts of the screen.")
print("Press Q to quit.")


# ==========================================
# 7. GAZE PREDICTION LOOP
# ==========================================

try:

    while True:

        success, frame = camera.read()

        if not success:
            print("Unable to read webcam frame.")
            break

        # IMPORTANT:
        # Do not flip the frame.
        # Calibration also uses the original frame.

        rgb_frame = cv2.cvtColor(
            frame,
            cv2.COLOR_BGR2RGB
        )

        mp_image = mp.Image(
            image_format=mp.ImageFormat.SRGB,
            data=rgb_frame
        )

        timestamp = time.monotonic_ns() // 1_000_000

        result = detector.detect_for_video(
            mp_image,
            timestamp
        )

        # Create screen
        screen = np.full(
            (HEIGHT, WIDTH, 3),
            (245, 249, 255),
            dtype=np.uint8
        )

        cv2.putText(
            screen,
            "CAREBRIDGE - Gaze Tracking",
            (40, 55),
            cv2.FONT_HERSHEY_SIMPLEX,
            1,
            (30, 55, 100),
            2
        )

        if result.face_landmarks:

            landmarks = result.face_landmarks[0]

            # Calculate eye features
            features = extract_features(landmarks)

            # Prepare prediction input
            input_data = np.array([
                features[0],
                features[1],
                1.0
            ])

            # Predict screen position
            predicted = input_data @ coefficients

            # No coordinate inversion
            predicted_x = np.clip(
                predicted[0], 0, 1
            )

            predicted_y = np.clip(
                predicted[1], 0, 1
            )

            # Smooth cursor
            smooth_x = (
                alpha * predicted_x +
                (1 - alpha) * smooth_x
            )

            smooth_y = (
                alpha * predicted_y +
                (1 - alpha) * smooth_y
            )

            # Convert to pixels
            cursor_x = int(
                smooth_x * (WIDTH - 1)
            )

            cursor_y = int(
                smooth_y * (HEIGHT - 1)
            )

            # Draw gaze cursor
            cv2.circle(
                screen,
                (cursor_x, cursor_y),
                18,
                (255, 120, 30),
                -1
            )

            cv2.circle(
                screen,
                (cursor_x, cursor_y),
                25,
                (255, 120, 30),
                2
            )

            cv2.putText(
                screen,
                f"X: {smooth_x:.2f}  Y: {smooth_y:.2f}",
                (40, 105),
                cv2.FONT_HERSHEY_SIMPLEX,
                0.7,
                (30, 55, 100),
                2
            )

            cv2.putText(
                screen,
                "Face detected",
                (40, 145),
                cv2.FONT_HERSHEY_SIMPLEX,
                0.6,
                (30, 120, 60),
                2
            )

        else:

            cv2.putText(
                screen,
                "Face not detected",
                (40, 105),
                cv2.FONT_HERSHEY_SIMPLEX,
                0.8,
                (0, 0, 200),
                2
            )

        cv2.imshow(
            "CAREBRIDGE Gaze Tracking",
            screen
        )

        if cv2.waitKey(1) & 0xFF == ord("q"):
            break


finally:

    camera.release()
    detector.close()
    cv2.destroyAllWindows()

    print("\nGaze tracking stopped.")
