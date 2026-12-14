
import cv2
import mediapipe as mp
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

timestamp = 0

while camera.isOpened():
    success, frame = camera.read()
    if not success:
        break

    rgb = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)

    image = mp.Image(
        image_format=mp.ImageFormat.SRGB,
        data=rgb
    )

    result = detector.detect_for_video(image, timestamp)
    timestamp += 33

    if result.face_landmarks:
        landmarks = result.face_landmarks[0]

        left_eye = [33, 133, 159, 145, 160, 144]
        right_eye = [362, 263, 386, 374, 387, 373]

        for index in left_eye:
            point = landmarks[index]
            x = int(point.x * frame.shape[1])
            y = int(point.y * frame.shape[0])
            cv2.circle(frame, (x, y), 4, (255, 0, 0), -1)

        for index in right_eye:
            point = landmarks[index]
            x = int(point.x * frame.shape[1])
            y = int(point.y * frame.shape[0])
            cv2.circle(frame, (x, y), 4, (0, 255, 255), -1)

    cv2.imshow("CAREBRIDGE - Eye Detection", frame)

    if cv2.waitKey(1) & 0xFF == ord("q"):
        break

camera.release()
detector.close()
cv2.destroyAllWindows()
