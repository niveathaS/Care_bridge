"""Local gaze estimation for the communication board.

Uses the standalone tracker's relative eyelid check and calibrated iris/head
features. Landmark estimates can be wrong under occlusion. This is experimental.
"""
import math
import time
from dataclasses import dataclass, field

import numpy as np

from gaze_calibration_v2 import head_matches

TILE_CENTRES = [((c + .5) / 3, (r + .5) / 2) for r in range(2) for c in range(3)]
TRAIN_TARGETS = [(.50, .50), (.06, .08), (.50, .08), (.94, .08), (.94, .50),
                 (.94, .92), (.50, .92), (.06, .92), (.06, .50), (.28, .29),
                 (.72, .29), (.72, .71), (.28, .71)] + TILE_CENTRES
VALIDATION_ORDER = (0, 3, 1, 4, 2, 5)
VALIDATION_TARGETS = [
    (TILE_CENTRES[i][0] + (-.035 if i % 3 == 2 else .035),
     TILE_CENTRES[i][1] + (.045 if i < 3 else -.045))
    for i in VALIDATION_ORDER
]
VALIDATION_NAMES = ["Water", "Position", "Emergency", "Toilet", "Discomfort", "Hunger"]
TILE_REGIONS = [((c + .04) / 3, (c + 1 - .04) / 3, (r + .05) / 2, (r + 1 - .05) / 2)
                for r in range(2) for c in range(3)]
REGIONS = [TILE_REGIONS[i] for i in VALIDATION_ORDER]
EYES = ((33, 133, (160, 158), (144, 153), 468),
        (362, 263, (385, 387), (380, 373), 473))


@dataclass
class Observation:
    opening: np.ndarray
    features: np.ndarray  # right, left, binocular
    shapes: dict = field(default_factory=dict)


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
}


def movement_levels(shapes):
    return {name: sum(float(shapes.get(key, 0.0)) for key in keys) / len(keys)
            for name, keys in MOVEMENTS.items()}


class ExpressionMonitor:
    """Compare visible face movements with the first calibration target."""

    def __init__(self, relaxed):
        self.relaxed = relaxed
        self.state = self.candidate = "NORMAL"
        self.since = 0.0
        self.score = 0.0
        self.movements = []

    def update(self, shapes, now):
        if shapes is None:
            raw, self.score, self.movements = "NO FACE", 0.0, []
        else:
            rise = {key: max(0.0, value - self.relaxed.get(key, 0.0))
                    for key, value in movement_levels(shapes).items()}
            self.score = (
                rise["brow lowered"]
                + max(rise["eyes tightened"], rise["cheeks raised"])
                + max(rise["nose wrinkled"], rise["upper lip raised"])
                + max(rise["lips pressed"], rise["mouth corners down"], rise["mouth stretched"])
            )
            self.movements = [key for key, value in rise.items() if value > .2]
            eyes_closed = (float(shapes.get("eyeBlinkLeft", 0.0))
                           + float(shapes.get("eyeBlinkRight", 0.0))) / 2 > .6
            if (eyes_closed and self.score >= .6) or self.score >= 1.4 or rise["mouth open"] >= .5:
                raw = "UNUSUAL"
            elif self.score >= .6:
                raw = "TENSE"
            elif eyes_closed:
                raw = "EYES CLOSED"
            else:
                raw = "NORMAL"
        if raw != self.candidate:
            self.candidate, self.since = raw, now
        elif now - self.since >= 1.0:
            self.state = raw
        return {"label": self.state, "score": round(self.score, 2),
                "movements": list(self.movements)}


def measure(landmarks, width, height, matrix, shapes):
    """Measure without requiring a wide-open eye or a low blink score."""
    if len(landmarks) < 478 or width <= 0 or height <= 0 or not shapes:
        return None, None, "Iris landmarks unavailable"
    p = np.array([(v.x * width, v.y * height) for v in landmarks], dtype=float)
    matrix = np.asarray(matrix, dtype=float)
    if matrix.shape != (4, 4) or not np.all(np.isfinite(matrix)):
        return None, None, "Face pose unavailable"
    norms = np.linalg.norm(matrix[:3, :3], axis=0)
    if np.any(norms < 1e-6):
        return None, None, "Face pose uncertain"
    rot = matrix[:3, :3] / norms
    yaw = math.atan2(rot[0, 2], rot[2, 2])
    pitch = math.asin(float(np.clip(-rot[1, 2], -1, 1)))
    roll = math.atan2(rot[1, 0], rot[1, 1])
    tx, ty, tz = matrix[:3, 3]
    pose = [yaw / .15, pitch / .15, roll / .15, tx / 4, ty / 4, tz / 8]
    openings, eyes, centers = [], [], []
    try:
        for index, (a, b, upper, lower, iris) in enumerate(EYES):
            line = p[b] - p[a]
            length = np.linalg.norm(line)
            if not np.isfinite(length) or length < 8:
                raise ValueError("Face too small")
            along = line / length
            down = np.array([-along[1], along[0]])
            opening = np.mean([(p[l] - p[u]) @ down for u, l in zip(upper, lower)]) / length
            offset = p[iris] - (p[a] + p[b]) / 2
            x, y = offset @ along / length, offset @ down / length
            if index == 0:
                lx = shapes['eyeLookOutRight'] - shapes['eyeLookInRight']
                ly = shapes['eyeLookDownRight'] - shapes['eyeLookUpRight']
            else:
                lx = shapes['eyeLookInLeft'] - shapes['eyeLookOutLeft']
                ly = shapes['eyeLookDownLeft'] - shapes['eyeLookUpLeft']
            openings.append(max(0., float(opening)))
            eyes.append([x, y, lx, ly])
            centers.append((p[a] + p[b]) / 2)
    except (KeyError, ValueError):
        return None, None, "Eye landmarks uncertain"

    def vector(v):
        x, y, lx, ly = v
        x, y = x / .05, y / .03
        return [x, y, x*x, y*y, x*y, lx / .2, ly / .2, *pose]

    vectors = np.array([vector(eyes[0]), vector(eyes[1]),
                        vector(np.mean(eyes, axis=0))], dtype=float)
    span = float(np.linalg.norm(centers[1] - centers[0]))
    if span < width * .03:
        return None, None, "Move closer to the camera"
    middle = (centers[0] + centers[1]) / 2
    head = np.array([middle[0] / width, middle[1] / height, span / width,
                     (p[1, 0] - middle[0]) / span])
    if not (np.all(np.isfinite(vectors)) and np.all(np.isfinite(head))
            and np.all(np.isfinite(openings))):
        return None, None, "Eye landmarks uncertain"
    return Observation(np.array(openings), vectors, dict(shapes)), head, "Face visible"


def opening_reference(frames):
    if len(frames) < 10:
        raise ValueError("Too few eye samples at the first dot.")
    values = np.array([o.opening for o, _ in frames])
    reference = np.percentile(values, 75, axis=0)
    reference[reference < .006] = 0
    if not np.any(reference > 0):
        raise ValueError("Eye view unclear. Adjust the camera and repeat calibration.")
    return reference


def usable_eyes(opening, reference):
    if reference is None or opening is None:
        return np.zeros(2, dtype=bool)
    return ((reference > 0) & np.isfinite(opening)
            & (opening >= np.maximum(.006, reference * .12)))


class Mapping:
    def __init__(self, center, weights):
        self.center, self.weights = center, weights

    @classmethod
    def fit(cls, x, y, strength):
        center = x.mean(axis=0)
        a = x - center
        weights = np.linalg.solve(a.T @ a + strength * np.eye(a.shape[1]), a.T @ (y - y.mean(axis=0)))
        obj = cls(center, weights)
        obj.offset = y.mean(axis=0)
        return obj

    def predict(self, x):
        return (x - self.center) @ self.weights + self.offset


class GazeFilter:
    """Speed-adaptive smoothing, reset after a lost or invalid frame."""
    def __init__(self):
        self.reset()

    def reset(self):
        self.value = self.speed = self.time = None

    def update(self, point, now=None):
        now = time.monotonic() if now is None else now
        value = np.asarray(point, dtype=float)
        if value.shape != (2,) or not np.all(np.isfinite(value)) or np.any(value < -.05) or np.any(value > 1.05):
            self.reset()
            return None
        if self.time is None or now < self.time or now - self.time > .5:
            self.value, self.speed, self.time = value.copy(), np.zeros(2), now
            return np.clip(value, 0, 1).tolist()
        dt = max(now - self.time, .001)
        alpha = lambda cutoff: 1 / (1 + 1 / (2 * math.pi * cutoff * dt))
        self.speed += alpha(1.) * ((value - self.value) / dt - self.speed)
        self.value += alpha(.6 + 1.5 * np.abs(self.speed)) * (value - self.value)
        self.time = now
        return np.clip(self.value, 0, 1).tolist()


class Calibration:
    def __init__(self):
        self.training, self.validation = {}, {}
        self.reference = self.head_reference = self.model = None
        self.face_monitor = None
        self.passed = False
        self.report = None

    def eye_status(self, observation):
        if observation is None:
            return "Eye view unclear"
        if self.reference is None:
            return "Learning comfortable eye opening"
        eyes = usable_eyes(observation.opening, self.reference)
        return ("Both eyes tracked" if np.all(eyes) else "Right eye only" if eyes[0]
                else "Left eye only" if eyes[1] else "Eye view unclear")

    def face_status(self, observation, now=None):
        now = time.monotonic() if now is None else now
        if self.face_monitor is None:
            return {"label": "BASELINE" if observation is not None else "NO FACE",
                    "score": 0.0, "movements": []}
        return self.face_monitor.update(observation.shapes if observation is not None else None, now)

    def feature(self, observation):
        if observation is None:
            return None
        eyes = usable_eyes(observation.opening, self.reference)
        if not np.any(eyes):
            return None
        return observation.features[2 if np.all(eyes) else 0 if eyes[0] else 1]

    def add(self, phase, index, frames, total):
        if phase == "train" and index == 0:
            self.reference = opening_reference(frames)
            baselines = [movement_levels(observation.shapes) for observation, _ in frames]
            self.face_monitor = ExpressionMonitor({
                name: float(np.median([sample[name] for sample in baselines]))
                for name in MOVEMENTS
            })
            self.training.clear()
            self.validation.clear()
        if self.reference is None:
            raise ValueError("Capture the first calibration dot first.")
        selected = [(self.feature(o), h) for o, h in frames]
        selected = [(f, h) for f, h in selected if f is not None]
        if len(selected) < 10 or len(selected) / max(1, total) < .65:
            raise ValueError("Too few usable eye frames. Adjust the camera and retry.")
        heads = np.array([h for _, h in selected])
        head = np.median(heads, axis=0)
        if np.percentile(np.linalg.norm(heads[:, :2] - head[:2], axis=1), 75) > .055:
            raise ValueError("Head position changed during capture. Repeat calibration.")
        (self.training if phase == "train" else self.validation)[index] = selected
        self.passed = False
        if phase == "train":
            self.model = None
            self.validation.clear()

    def fit(self):
        if set(self.training) != set(range(len(TRAIN_TARGETS))):
            raise ValueError("Complete every training dot first.")
        heads = np.array([np.median([h for _, h in self.training[i]], axis=0)
                          for i in range(len(TRAIN_TARGETS))])
        reference = np.median(heads, axis=0)
        if not all(head_matches(h, reference) for h in heads):
            raise ValueError("Head position changed across targets. Repeat calibration.")
        x = np.concatenate([np.array([f for f, _ in self.training[i]]) for i in range(len(TRAIN_TARGETS))])
        groups = np.concatenate([np.full(len(self.training[i]), i) for i in range(len(TRAIN_TARGETS))])
        y = np.asarray(TRAIN_TARGETS)[groups]
        # Leave out whole dots when choosing regularization.
        def error(strength):
            errors = []
            for i in range(len(TRAIN_TARGETS)):
                test = groups == i
                model = Mapping.fit(x[~test], y[~test], strength)
                errors.append(np.linalg.norm(model.predict(x[test]) - y[test], axis=1).mean())
            return float(np.mean(errors))
        strength, held_out = min(((s, error(s)) for s in (.1, .3, 1, 3, 10, 30, 100)), key=lambda t: t[1])
        model = Mapping.fit(x, y, strength)
        fit_error = float(np.sqrt(np.mean((model.predict(x) - y) ** 2)))
        self.model, self.head_reference = model, reference
        self.report = {"model": "relative-opening ridge", "fit_error": round(fit_error, 3),
                       "held_out_error": round(held_out, 3)}
        return self.report

    def predict(self, observation, head):
        feature = self.feature(observation)
        if self.model is None or feature is None or not head_matches(head, self.head_reference):
            return None
        return self.model.predict(feature)

    def validate(self, width=1280, height=720):
        if self.model is None or set(self.validation) != set(range(len(VALIDATION_TARGETS))):
            raise ValueError("Complete every independent check first.")
        results = []
        pixel_errors, all_tile_hits, all_rows, all_selectable = [], 0, 0, 0
        total_frames = 0
        for i, frames in sorted(self.validation.items()):
            x0, x1, y0, y1 = REGIONS[i]
            hits = row_hits = selectable_hits = 0
            for feature, head in frames:
                p = self.model.predict(feature) if head_matches(head, self.head_reference) else None
                if p is None:
                    total_frames += 1
                    continue
                total_frames += 1
                truth = np.asarray(VALIDATION_TARGETS[i])
                pixel_errors.append(float(np.linalg.norm((p - truth) * np.asarray([width, height]))))
                if x0 <= p[0] <= x1 and y0 <= p[1] <= y1:
                    hits += 1
                    all_tile_hits += 1
                if int(np.clip(p[1], 0, .999) * 2) == VALIDATION_ORDER[i] // 3:
                    row_hits += 1
                    all_rows += 1
                if any(a <= p[0] <= b and c <= p[1] <= d for a, b, c, d in TILE_REGIONS):
                    selectable_hits += 1
                    all_selectable += 1
            fraction = hits / max(1, len(frames))
            results.append({"target": VALIDATION_NAMES[i], "passed": fraction >= .8,
                            "in_region": round(fraction, 2),
                            "row_accuracy": round(row_hits / max(1, len(frames)), 2),
                            "selectable": round(selectable_hits / max(1, len(frames)), 2)})
        denominator = max(1, total_frames)
        row_accuracy = all_rows / denominator
        right_tile_accuracy = all_tile_hits / denominator
        selectable_accuracy = all_selectable / denominator
        self.passed = row_accuracy >= .8 and right_tile_accuracy >= .8 and selectable_accuracy >= .8
        self.report = {**(self.report or {}), "passed": self.passed,
                       "row_accuracy": round(row_accuracy, 2),
                       "right_tile_accuracy": round(right_tile_accuracy, 2),
                       "selectable_accuracy": round(selectable_accuracy, 2),
                       "typical_error_pixels": round(float(np.median(pixel_errors)), 1)
                           if pixel_errors else None,
                       "screen": {"width": width, "height": height}, "targets": results}
        return self.report
