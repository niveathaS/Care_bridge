"""Webcam gaze and facial-expression tracker.

Student prototype for testing with volunteers. It is NOT a medical device and it
cannot tell how a person feels: it only reports where the eyes seem to point and
which facial movements it sees. No video or images are saved.

    python eye_tracker.py --check     test the camera and face model (5 seconds)
    python eye_tracker.py             calibrate, measure accuracy, then track

Keys: SPACE continue | C calibrate again | H ask "how do you feel?" | T tiles
      V camera picture | Q or Esc quit
"""
import argparse
import ctypes
import math
import sys
import time
from pathlib import Path

import cv2
import mediapipe as mp
import numpy as np
from mediapipe.tasks import python as mp_python
from mediapipe.tasks.python import vision

MODEL_PATH = Path(__file__).with_name("face_landmarker.task")
WINDOW = "Eye tracker"
FONT = cv2.FONT_HERSHEY_SIMPLEX

TILES = ["WATER", "TOILET", "PAIN", "NURSE", "YES", "NO"]  # 3 columns x 2 rows
DWELL_SECONDS = 3.0

# Screen positions as fractions of width and height
CALIBRATION_POINTS = [
    (.50, .50), (.06, .08), (.50, .08), (.94, .08), (.94, .50), (.94, .92), (.50, .92),
    (.06, .92), (.06, .50), (.28, .29), (.72, .29), (.72, .71), (.28, .71),
]
TEST_POINTS = [((c + .5) / 3, (r + .5) / 2) for r in range(2) for c in range(3)]  # tile centres
SETTLE_SECONDS, RECORD_SECONDS, MIN_SAMPLES = 1.0, 1.5, 10

# Facial movements and the MediaPipe blendshapes that measure them
MOVEMENTS = {
    "brow lowered": ("browDownLeft", "browDownRight"),
    "eyes tightened": ("eyeSquintLeft", "eyeSquintRight"),
    "cheeks raised": ("cheekSquintLeft", "cheekSquintRight"),
    "nose wrinkled": ("noseSneerLeft", "noseSneerRight"),
    "upper lip raised": ("mouthUpperUpLeft", "mouthUpperUpRight"),
    "lips pressed": ("mouthPressLeft", "mouthPressRight"),
    "mouth corners down": ("mouthFrownLeft", "mouthFrownRight"),
    "mouth stretched": ("mouthStretchLeft", "mouthStretchRight"),
    "mouth open": ("jawOpen",),
    "smile": ("mouthSmileLeft", "mouthSmileRight"),
    "inner brows raised": ("browInnerUp",),
    "outer brows raised": ("browOuterUpLeft", "browOuterUpRight"),
    "eyes wide": ("eyeWideLeft", "eyeWideRight"),
}

# Rise that counts as a clear movement. MediaPipe reports some movements weakly.
FULL = {"brow lowered": .4, "eyes tightened": .3, "cheeks raised": .2, "nose wrinkled": .2,
        "upper lip raised": .3, "lips pressed": .3, "mouth corners down": .2, "mouth stretched": .2,
        "mouth open": .5, "smile": .5, "inner brows raised": .4, "outer brows raised": .4,
        "eyes wide": .2}
FEELING_AT = 0.5
ASK_ABOUT = ("PAIN", "SCARED / SURPRISED", "ANGRY", "SAD")
FEELING_TILES = ["GOOD", "PAIN", "SAD", "SCARED", "TIRED", "CALL NURSE"]
ASK_AFTER_SECONDS, QUESTION_SECONDS, ASK_AGAIN_SECONDS = 3.0, 20.0, 30.0

# Starting values to tune on volunteers. They are NOT clinical cut-offs.
TENSE_AT = 0.6         # total rise above the person's own relaxed face
UNUSUAL_AT = 1.4
MOUTH_OPEN_AT = 0.5
EYES_CLOSED_AT = 0.6
HOLD_SECONDS = 1.0     # a state must last this long, so blinks do not flicker
COLOURS = {"NORMAL": (0, 200, 0), "TENSE": (0, 165, 255), "UNUSUAL": (0, 0, 255),
           "EYES CLOSED": (180, 180, 180), "NO FACE": (180, 180, 180)}


# ---------------------------------------------------------------- camera and face
class Face:
    def __init__(self, points, shapes, matrix):
        self.points = points    # 478 landmarks in camera pixels
        self.shapes = shapes    # blendshape name -> 0..1
        self.matrix = matrix    # 4x4 head pose
        self.eyes_closed = (shapes["eyeBlinkLeft"] + shapes["eyeBlinkRight"]) / 2 > EYES_CLOSED_AT


class FaceCamera:
    def __init__(self, index):
        backend = cv2.CAP_DSHOW if sys.platform == "win32" else cv2.CAP_ANY
        self.capture = cv2.VideoCapture(index, backend)
        self.capture.set(cv2.CAP_PROP_FRAME_WIDTH, 1280)
        self.capture.set(cv2.CAP_PROP_FRAME_HEIGHT, 720)
        if not self.capture.isOpened():
            raise SystemExit("Cannot open the camera. Close Teams or Zoom, allow camera access in "
                             "Windows settings, or try: python eye_tracker.py --camera 1")
        options = vision.FaceLandmarkerOptions(
            base_options=mp_python.BaseOptions(model_asset_buffer=MODEL_PATH.read_bytes()),
            running_mode=vision.RunningMode.VIDEO,
            num_faces=1,
            output_face_blendshapes=True,
            output_facial_transformation_matrixes=True,
        )
        self.landmarker = vision.FaceLandmarker.create_from_options(options)
        self.timestamp = 0

    def read(self):
        """Return (frame, Face or None)."""
        ok, frame = self.capture.read()
        if not ok:
            raise SystemExit("The camera stopped sending pictures.")
        self.timestamp = max(self.timestamp + 1, int(time.monotonic() * 1000))  # must increase
        rgb = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)
        image = mp.Image(image_format=mp.ImageFormat.SRGB, data=rgb)
        result = self.landmarker.detect_for_video(image, self.timestamp)
        if not result.face_landmarks:
            return frame, None
        height, width = frame.shape[:2]
        points = np.array([(p.x * width, p.y * height) for p in result.face_landmarks[0]])
        shapes = {c.category_name: c.score for c in result.face_blendshapes[0]}
        return frame, Face(points, shapes, np.array(result.facial_transformation_matrixes[0]))

    def close(self):
        self.landmarker.close()
        self.capture.release()


# ---------------------------------------------------------------- gaze
def iris_offset(points, left, right, iris):
    """Iris position inside one eye, measured from the eye corners (eyelids move too much)."""
    a, b = points[left], points[right]
    width = np.linalg.norm(b - a) + 1e-6
    along = (b - a) / width
    down = np.array([-along[1], along[0]])
    from_centre = points[iris] - (a + b) / 2
    return np.array([from_centre @ along, from_centre @ down]) / width


def gaze_features(face):
    """Numbers that change when the eyes or head move."""
    x, y = (iris_offset(face.points, 33, 133, 468) + iris_offset(face.points, 362, 263, 473)) / 2
    s = face.shapes
    look_x = (s["eyeLookInLeft"] + s["eyeLookOutRight"]
              - s["eyeLookOutLeft"] - s["eyeLookInRight"]) / 2
    look_y = (s["eyeLookDownLeft"] + s["eyeLookDownRight"]
              - s["eyeLookUpLeft"] - s["eyeLookUpRight"]) / 2
    rotation = face.matrix[:3, :3] / np.linalg.norm(face.matrix[:3, :3], axis=0)
    yaw = math.atan2(rotation[0, 2], rotation[2, 2])
    pitch = math.asin(float(np.clip(-rotation[1, 2], -1, 1)))
    roll = math.atan2(rotation[1, 0], rotation[1, 1])
    tx, ty, tz = face.matrix[:3, 3]
    x, y = x / 0.05, y / 0.03  # fixed scales, so a still head is not magnified into noise
    return np.array([x, y, x * x, y * y, x * y, look_x / 0.2, look_y / 0.2,
                     yaw / 0.15, pitch / 0.15, roll / 0.15, tx / 4, ty / 4, tz / 8])


class GazeModel:
    """Ridge regression from eye and head features to a screen position (0..1)."""

    def fit(self, features, targets, groups):
        X, Y, groups = np.array(features), np.array(targets), np.array(groups)

        def unseen_error(strength):
            """Error on a calibration dot that was left out of the fit."""
            errors = []
            for g in np.unique(groups):
                self._solve(X[groups != g], Y[groups != g], strength)
                guess = self.predict(X[groups == g])
                errors.append(np.linalg.norm(guess - Y[groups == g], axis=1).mean())
            return np.mean(errors)

        best = min((0.1, 0.3, 1, 3, 10, 30, 100), key=unseen_error)
        self._solve(X, Y, best)
        return self

    def _solve(self, X, Y, strength):
        self.mean, self.offset = X.mean(axis=0), Y.mean(axis=0)
        A = X - self.mean
        self.weights = np.linalg.solve(A.T @ A + strength * np.eye(A.shape[1]),
                                       A.T @ (Y - self.offset))

    def predict(self, features):
        return (features - self.mean) @ self.weights + self.offset


class OneEuroFilter:
    """Steady when the eyes are still, quick when they move (Casiez et al., 2012)."""

    def __init__(self, min_cutoff=0.6, beta=1.5):
        self.min_cutoff, self.beta, self.time = min_cutoff, beta, None

    def __call__(self, value, now):
        if self.time is None or now - self.time > 0.5:  # start again after a gap
            self.value, self.speed, self.time = value, np.zeros_like(value), now
            return value
        dt = max(now - self.time, 1e-3)

        def alpha(cutoff):
            return 1 / (1 + 1 / (2 * math.pi * cutoff * dt))

        self.speed = self.speed + alpha(1.0) * ((value - self.value) / dt - self.speed)
        cutoff = self.min_cutoff + self.beta * np.abs(self.speed)
        self.value = self.value + alpha(cutoff) * (value - self.value)
        self.time = now
        return self.value


def tile_at(point):
    x, y = np.clip(point, 0, 0.999)
    return int(y * 2) * 3 + int(x * 3)


# ---------------------------------------------------------------- facial expression
def movement_levels(face):
    return {name: sum(face.shapes[k] for k in keys) / len(keys) for name, keys in MOVEMENTS.items()}


def feeling_strengths(rise, eyes_closed):
    """How closely the face matches each pattern, 0..1. Patterns, not probabilities."""
    n = {k: min(v / FULL[k], 1.0) for k, v in rise.items()}
    return {
        "PAIN": (n["brow lowered"]
                 + max(n["eyes tightened"], n["cheeks raised"], float(eyes_closed))
                 + max(n["nose wrinkled"], n["upper lip raised"], n["mouth stretched"])) / 3,
        "SCARED / SURPRISED": (max(n["inner brows raised"], n["outer brows raised"])
                               + n["eyes wide"]
                               + max(n["mouth open"], n["mouth stretched"])) / 3,
        "ANGRY": math.sqrt(n["brow lowered"] * n["lips pressed"]),
        "SAD": math.sqrt(n["mouth corners down"] * n["inner brows raised"]),
        "HAPPY": n["smile"],
    }


def choose_feeling(strengths, eyes_closed):
    if strengths["PAIN"] >= FEELING_AT:  # pain wins ties: missing it is the worse mistake
        return "PAIN"
    best = max(strengths, key=strengths.get)
    if strengths[best] >= FEELING_AT:
        return best
    return "RESTING" if eyes_closed else "CALM"


class Steady:
    """A value that changes only after the new one has lasted HOLD_SECONDS."""

    def __init__(self, value):
        self.value = self.candidate = value
        self.since = 0.0

    def update(self, raw, now):
        if raw != self.candidate:
            self.candidate, self.since = raw, now
        elif now - self.since >= HOLD_SECONDS:
            self.value = raw
        return self.value


class ExpressionMonitor:
    """Compares the face with the same person's relaxed face.

    Status (NORMAL / TENSE / UNUSUAL) loosely follows the face item of the CPOT
    nursing pain scale. The feeling is a guess from common expression patterns.
    Neither has been validated, and neither says what the person really feels.
    """

    def __init__(self, relaxed):
        self.relaxed = relaxed
        self._state, self._feeling = Steady("NORMAL"), Steady("CALM")
        self._level = Steady(0)
        self.state, self.feeling, self.face_score = "NORMAL", "CALM", 0
        self.score, self.movements, self.strengths = 0.0, [], {}

    def update(self, face, now):
        if face is None:
            status, feeling, level = "NO FACE", "NO FACE", None
            self.score, self.movements, self.strengths = 0.0, [], {}
        else:
            rise = {k: max(0.0, v - self.relaxed[k]) for k, v in movement_levels(face).items()}
            self.score = (
                rise["brow lowered"]
                + max(rise["eyes tightened"], rise["cheeks raised"])
                + max(rise["nose wrinkled"], rise["upper lip raised"])
                + max(rise["lips pressed"], rise["mouth corners down"], rise["mouth stretched"]))
            self.movements = [k for k, v in rise.items() if v > 0.2]
            grimace = self.score >= TENSE_AT and face.eyes_closed
            if grimace or self.score >= UNUSUAL_AT or rise["mouth open"] >= MOUTH_OPEN_AT:
                status = "UNUSUAL"
            elif self.score >= TENSE_AT:
                status = "TENSE"
            elif face.eyes_closed:
                status = "EYES CLOSED"
            else:
                status = "NORMAL"
            # 0 relaxed, 1 tense, 2 grimacing (tense with eyes shut, or very strong tension)
            level = 2 if grimace or self.score >= UNUSUAL_AT else int(self.score >= TENSE_AT)
            self.strengths = feeling_strengths(rise, face.eyes_closed)
            feeling = choose_feeling(self.strengths, face.eyes_closed)
        self.state = self._state.update(status, now)
        self.feeling = self._feeling.update(feeling, now)
        self.face_score = self._level.update(level, now)
        return self.state


# ---------------------------------------------------------------- screen
def screen_size():
    if sys.platform == "win32":
        user32 = ctypes.windll.user32
        user32.SetProcessDPIAware()  # real pixels, not Windows-scaled ones
        return user32.GetSystemMetrics(0), user32.GetSystemMetrics(1)
    return 1280, 720


def blank(size):
    return np.zeros((size[1], size[0], 3), np.uint8)


def write(canvas, message, centre, scale=0.8, colour=(255, 255, 255)):
    (width, height), _ = cv2.getTextSize(message, FONT, scale, 2)
    origin = (int(centre[0] - width / 2), int(centre[1] + height / 2))
    cv2.putText(canvas, message, origin, FONT, scale, colour, 2, cv2.LINE_AA)


def face_view(frame, face, width):
    """Camera picture with green dots on the face, mirrored like a selfie."""
    view = frame.copy()
    if face:
        radius = max(1, view.shape[1] // 640)
        for x, y in face.points.astype(int):
            cv2.circle(view, (int(x), int(y)), radius, (0, 255, 0), -1)
    view = cv2.flip(view, 1)
    return cv2.resize(view, (width, width * view.shape[0] // view.shape[1]))


def paste(canvas, image, left, top):
    canvas[top:top + image.shape[0], left:left + image.shape[1]] = image


def show(canvas):
    cv2.imshow(WINDOW, canvas)
    key = ord(chr(cv2.waitKey(1) & 0xFF).lower())
    if key in (ord("q"), 27):
        raise KeyboardInterrupt
    return key


def wait_for_space(camera, size, lines):
    """Show the camera picture and instructions until SPACE or C is pressed."""
    width, height = size
    while True:
        frame, face = camera.read()
        canvas = blank(size)
        view = face_view(frame, face, width * 2 // 5)
        paste(canvas, view, (width - view.shape[1]) // 2, (height - view.shape[0]) // 2)
        for i, line in enumerate(lines):
            write(canvas, line, (width / 2, 40 + 36 * i))
        if face is None:
            write(canvas, "No face found: face the camera and add light",
                  (width / 2, height - 40), colour=(0, 165, 255))
        key = show(canvas)
        if face is not None and key in (ord(" "), ord("c")):
            return key


def look_at(camera, size, point, caption):
    """Show a dot and return the frames recorded while the person looks at it."""
    centre = (int(point[0] * size[0]), int(point[1] * size[1]))
    recorded, start = [], time.monotonic()
    while True:
        _, face = camera.read()
        elapsed = time.monotonic() - start
        canvas = blank(size)
        radius = int(30 - 20 * min(elapsed / SETTLE_SECONDS, 1))
        colour = (0, 255, 255) if elapsed < SETTLE_SECONDS else (0, 255, 0)
        cv2.circle(canvas, centre, radius, colour, -1)
        cv2.circle(canvas, centre, 3, (0, 0, 0), -1)
        write(canvas, caption if face else "No face found",
              (size[0] / 2, size[1] * 0.62), 0.6, (110, 110, 110))
        show(canvas)
        # Skip blinks, but never get stuck if the eyelids look low for this person
        if face and elapsed > SETTLE_SECONDS and (not face.eyes_closed or elapsed > 6):
            recorded.append(face)
        if elapsed >= SETTLE_SECONDS + RECORD_SECONDS and len(recorded) >= MIN_SAMPLES:
            return recorded


def calibrate(camera, size):
    wait_for_space(camera, size, ["Keep your head still and your face relaxed.",
                                  "Press SPACE, then look at each dot until it moves."])
    features, targets, groups, relaxed = [], [], [], []
    for number, point in enumerate(CALIBRATION_POINTS):
        caption = f"Calibration {number + 1}/{len(CALIBRATION_POINTS)}"
        for face in look_at(camera, size, point, caption):
            features.append(gaze_features(face))
            targets.append(point)
            groups.append(number)
            if number == 0:  # first dot also records the relaxed face
                relaxed.append(movement_levels(face))
    model = GazeModel().fit(features, targets, groups)
    relaxed_face = {k: float(np.median([r[k] for r in relaxed])) for k in MOVEMENTS}

    # Measure accuracy on positions the model never saw
    errors, correct = [], []
    for number, point in enumerate(TEST_POINTS):
        caption = f"Accuracy test {number + 1}/{len(TEST_POINTS)}"
        for face in look_at(camera, size, point, caption):
            guess = model.predict(gaze_features(face))
            errors.append(np.linalg.norm((guess - point) * size))
            correct.append(tile_at(guess) == number)
    report = [f"Typical error: {np.median(errors):.0f} pixels on a {size[0]}x{size[1]} screen",
              f"Right tile in {np.mean(correct):.0%} of test frames",
              "SPACE = start tracking    C = calibrate again"]
    print(report[0])
    print(report[1])
    return model, relaxed_face, report


def track(camera, size, model, relaxed_face):
    """Live tracking. Returns when C is pressed."""
    width, height = size
    smooth, monitor = OneEuroFilter(), ExpressionMonitor(relaxed_face)
    gaze = tile = chosen = closed_since = None
    tile_since = chosen_until = 0.0
    selected, tiles_on, preview_on = False, True, True
    question_until = ask_after = 0.0
    distressed_since, ask_now, banner, asked_about = None, False, "", ""
    locked = None  # tile under the eyes when the choices change; look away before using it
    frames, last_print = 0, time.monotonic()
    while True:
        frame, face = camera.read()
        now = time.monotonic()
        state = monitor.update(face, now)

        closed_since = (closed_since or now) if face and face.eyes_closed else None
        if face is None:
            gaze = None
        elif not face.eyes_closed:  # during a blink the dot stays where it was
            gaze = np.clip(smooth(model.predict(gaze_features(face)), now), 0, 1)

        # If the face looks distressed, ask: the patient's own answer beats any guess
        distressed = monitor.feeling in ASK_ABOUT or state == "UNUSUAL"
        distressed_since = (distressed_since or now) if distressed else None
        if question_until and now >= question_until:
            question_until, ask_after, tile = 0.0, now + ASK_AGAIN_SECONDS, None
            locked = None if gaze is None else tile_at(gaze)
            print("NO ANSWER - please check the patient")
        due = (distressed_since is not None and now - distressed_since >= ASK_AFTER_SECONDS
               and now >= ask_after)
        if tiles_on and not question_until and (due or ask_now):
            question_until, tile = now + QUESTION_SECONDS, None
            locked = None if gaze is None else tile_at(gaze)  # no accidental "GOOD"
            asked_about = monitor.feeling
            print(f"ASKING: how do you feel? (face looks {asked_about})")
        ask_now = False
        labels = FEELING_TILES if question_until else TILES

        # Dwell selection: same tile for DWELL_SECONDS, never while the eyes stay shut
        shut = closed_since is not None and now - closed_since > 0.4
        looking_at = tile_at(gaze) if tiles_on and gaze is not None and not shut else None
        if looking_at is not None:
            if looking_at == locked:
                looking_at = None
            else:
                locked = None
        if looking_at != tile:
            tile, tile_since, selected = looking_at, now, False
        elif tile is not None and not selected and now - tile_since >= DWELL_SECONDS:
            selected, chosen, chosen_until = True, labels[tile], now + 3
            if question_until:  # show both: the answer and what the face looked like
                banner = f"Patient says: {chosen} (face looked {asked_about})"
                print(f"PATIENT SAYS: {chosen} (face looked {asked_about})")
                question_until, ask_after = 0.0, now + ASK_AGAIN_SECONDS
                tile, locked = None, looking_at
            else:
                banner = f"Selected: {chosen}"
                print(f"SELECTED: {chosen}")

        canvas = blank(size)
        if tiles_on:
            for i, label in enumerate(labels):
                column, row = i % 3, i // 3
                left, top = column * width // 3 + 6, row * height // 2 + 6
                right, bottom = (column + 1) * width // 3 - 6, (row + 1) * height // 2 - 6
                fill = (110, 70, 30) if i == tile else (40, 40, 40)
                cv2.rectangle(canvas, (left, top), (right, bottom), fill, -1)
                if i == tile:
                    done = min((now - tile_since) / DWELL_SECONDS, 1)
                    end = left + int((right - left) * done)
                    cv2.rectangle(canvas, (left, bottom - 16), (end, bottom), (0, 255, 255), -1)
                write(canvas, label, ((left + right) / 2, (top + bottom) / 2), 1.6)
        if preview_on:
            view = face_view(frame, face, width // 7)
            paste(canvas, view, (width - view.shape[1]) // 2, height - view.shape[0] - 28)
        write(canvas, f"Face: {state}  -  looks: {monitor.feeling}", (width / 2, 34), 1.0,
              COLOURS[state])
        write(canvas, ", ".join(monitor.movements), (width / 2, 68), 0.6, (200, 200, 200))
        if chosen and now < chosen_until:
            write(canvas, banner, (width / 2, 115), 1.4, (0, 255, 255))
        elif question_until:
            write(canvas, "How do you feel? Look at your answer", (width / 2, 115), 1.2,
                  (0, 255, 255))
        if gaze is not None:
            dot = (int(gaze[0] * width), int(gaze[1] * height))
            cv2.circle(canvas, dot, 18, (0, 0, 255), 3)
            cv2.circle(canvas, dot, 4, (0, 0, 255), -1)

        frames += 1
        if now - last_print >= 1:  # one status line per second in the Command Prompt
            where = "--" if gaze is None else f"x={gaze[0] * width:.0f} y={gaze[1] * height:.0f}"
            print(f"gaze {where:<14} face: {state:<11} looks: {monitor.feeling:<18} "
                  f"{frames / (now - last_print):.0f} fps  {', '.join(monitor.movements)}")
            frames, last_print = 0, now

        key = show(canvas)
        if key == ord("c"):
            return
        if key == ord("t"):
            tiles_on = not tiles_on
        if key == ord("v"):
            preview_on = not preview_on
        if key == ord("h"):
            ask_now = True


def check(camera):
    print("Testing for 5 seconds. Look at the camera...")
    start, frames, found = time.monotonic(), 0, 0
    while time.monotonic() - start < 5:
        frame, face = camera.read()
        frames += 1
        found += face is not None
        cv2.imshow(WINDOW, face_view(frame, face, 640))
        cv2.waitKey(1)
    elapsed = time.monotonic() - start
    print(f"Camera: {frame.shape[1]}x{frame.shape[0]} at {frames / elapsed:.0f} frames per second")
    print(f"Face found in {found / frames:.0%} of frames")


def main():
    parser = argparse.ArgumentParser(description="Webcam gaze and expression tracker (prototype)")
    parser.add_argument("--camera", type=int, default=0, help="camera number, default 0")
    parser.add_argument("--check", action="store_true", help="test camera and model, then exit")
    args = parser.parse_args()
    if not MODEL_PATH.exists():
        raise SystemExit(f"face_landmarker.task is missing. Put it here: {MODEL_PATH}")

    size = screen_size()
    camera = FaceCamera(args.camera)
    try:
        if args.check:
            check(camera)
            return
        cv2.namedWindow(WINDOW, cv2.WINDOW_NORMAL)
        cv2.setWindowProperty(WINDOW, cv2.WND_PROP_FULLSCREEN, cv2.WINDOW_FULLSCREEN)
        while True:
            model, relaxed_face, report = calibrate(camera, size)
            if wait_for_space(camera, size, report) == ord(" "):
                track(camera, size, model, relaxed_face)
    except KeyboardInterrupt:
        print("Stopped.")
    finally:
        camera.close()
        cv2.destroyAllWindows()


if __name__ == "__main__":
    main()
