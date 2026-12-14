
import cv2
import mediapipe as mp
import numpy as np
import json
import time

from mediapipe.tasks import python
from mediapipe.tasks.python import vision

MODEL_PATH = "eye_tracking/face_landmarker.task"

# Five screen positions, normalized between 0 and 1
TARGETS = [
    (0.15, 0.15),  # Top-left
    (0.85, 0.15),  # Top-right
    (0.50, 0.50),  # Centre
    (0.15, 0.85),  # Bottom-left
    (0.85, 0.85)   # Bottom-right
]

WIDTH = 1280
HEIGHT = 720
SAMPLES_PER_TARGET = 60

# MediaPipe setup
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
camera.set(cv2.CAP_PROP_FRAME_WIDTH, 640)
camera.set(cv2.CAP_PROP_FRAME_HEIGHT, 480)

if not camera.isOpened():
    print("Camera unavailable")
    detector.close()
    exit()

# Eye landmark groups
LEFT_IRIS = [468, 469, 470, 471, 472]
RIGHT_IRIS = [473, 474, 475, 476, 477]

LEFT_EYE = [33, 133, 159, 145]
RIGHT_EYE = [362, 263, 386, 374]


def get_eye_features(landmarks, iris_indices, eye_indices):
    iris_x = np.mean([landmarks[i].x for i in iris_indices])
    iris_y = np.mean([landmarks[i].y for i in iris_indices])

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


def extract_features(landmarks):
    lx, ly = get_eye_features(
        landmarks, LEFT_IRIS, LEFT_EYE
    )

    rx, ry = get_eye_features(
        landmarks, RIGHT_IRIS, RIGHT_EYE
    )

    # Average both eyes
    return [(lx + rx) / 2, (ly + ry) / 2]


def draw_target(target, message):
    screen = np.zeros((HEIGHT, WIDTH, 3), dtype=np.uint8)
    screen[:] = (245, 249, 255)

    x = int(target[0] * WIDTH)
    y = int(target[1] * HEIGHT)

    cv2.putText(
        screen,
        message,
        (30, 55),
        cv2.FONT_HERSHEY_SIMPLEX,
        0.8,
        (40, 40, 40),
        2
    )

    cv2.circle(screen, (x, y), 24, (0, 100, 255), -1)
    cv2.circle(screen, (x, y), 35, (0, 100, 255), 3)

    return screen


cv2.namedWindow("CAREBRIDGE Calibration", cv2.WINDOW_NORMAL)
cv2.setWindowProperty(
    "CAREBRIDGE Calibration",
    cv2.WND_PROP_FULLSCREEN,
    cv2.WINDOW_FULLSCREEN
)

all_features = []
all_targets = []

print("Gaze calibration starting.")
print("Look at each red target when it appears.")
print("Press Q to cancel.")

try:
    for index, target in enumerate(TARGETS):

        target_features = []

        # Show target for 2 seconds before collecting samples
        start = time.time()

        while time.time() - start < 2:
            screen = draw_target(
                target,
                f"Calibration {index + 1}/5 - Look at the red dot"
            )
            cv2.imshow("CAREBRIDGE Calibration", screen)

            if cv2.waitKey(1) & 0xFF == ord("q"):
                raise KeyboardInterrupt

        # Collect gaze samples for approximately 3 seconds
        start = time.time()

        while time.time() - start < 3:
            success, frame = camera.read()

            if not success:
                continue

            rgb = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)

            image = mp.Image(
                image_format=mp.ImageFormat.SRGB,
                data=rgb
            )

            timestamp = time.monotonic_ns() // 1_000_000
            result = detector.detect_for_video(image, timestamp)

            if result.face_landmarks:
                features = extract_features(
                    result.face_landmarks[0]
                )
                target_features.append(features)

            screen = draw_target(
                target,
                f"Calibration {index + 1}/5 - Keep looking at the dot"
            )
            cv2.imshow("CAREBRIDGE Calibration", screen)

            if cv2.waitKey(1) & 0xFF == ord("q"):
                raise KeyboardInterrupt

        if len(target_features) < 10:
            print("Not enough face samples. Please try again.")
            raise SystemExit

        average_features = np.mean(target_features, axis=0)

        all_features.append(average_features.tolist())
        all_targets.append(list(target))

        print(f"Target {index + 1}/5 completed.")

    # Fit a simple linear mapping from eye features to screen position
    X = np.array(all_features)
    Y = np.array(all_targets)

    X_with_bias = np.column_stack([
        X,
        np.ones(len(X))
    ])

    coefficients, _, _, _ = np.linalg.lstsq(
        X_with_bias, Y, rcond=None
    )

    calibration_data = {
        "features": all_features,
        "targets": all_targets,
        "coefficients": coefficients.tolist()
    }

    with open(
        "eye_tracking/calibration_data.json",
        "w"
    ) as file:
        json.dump(calibration_data, file, indent=4)

    print("\nCalibration completed!")
    print("Saved: eye_tracking/calibration_data.json")

except KeyboardInterrupt:
    print("\nCalibration cancelled.")

finally:
    camera.release()
    detector.close()
    cv2.destroyAllWindows()
