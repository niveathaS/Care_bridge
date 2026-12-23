"""Experimental webcam gaze calibration for the local communication board."""
import numpy as np

TRAIN_TARGETS = [(0.15, 0.15), (0.85, 0.15), (0.5, 0.5), (0.15, 0.85), (0.85, 0.85),
                 (0.5, 0.15), (0.15, 0.5), (0.85, 0.5), (0.5, 0.85)]
VALIDATION_TARGETS = [(0.26, 0.145), (0.74, 0.145), (0.26, 0.405), (0.74, 0.405),
                      (0.26, 0.665), (0.74, 0.665), (0.26, 0.905), (0.74, 0.905)]
VALIDATION_NAMES = ["Water", "Emergency", "Discomfort", "Position", "Toilet", "Hunger", "Cancel", "Confirm"]
REGIONS = [(0.04, 0.48, 0.04, 0.25), (0.52, 0.96, 0.04, 0.25),
           (0.04, 0.48, 0.30, 0.51), (0.52, 0.96, 0.30, 0.51),
           (0.04, 0.48, 0.56, 0.77), (0.52, 0.96, 0.56, 0.77),
           (0.04, 0.48, 0.83, 0.98), (0.52, 0.96, 0.83, 0.98)]


def measure(face, width, height):
    """Return eye-axis features and a coarse head-position check, or a quality reason."""
    if len(face) < 478 or width <= 0 or height <= 0:
        return None, None, "Iris landmarks unavailable"

    def xy(index):
        return np.array([face[index].x * width, face[index].y * height], dtype=float)

    eyes = []
    for corners, lids, iris in [((33, 133), (159, 145), range(468, 473)),
                                ((362, 263), (386, 374), range(473, 478))]:
        a, b = sorted((xy(corners[0]), xy(corners[1])), key=lambda p: p[0])
        axis = b - a
        length = np.linalg.norm(axis)
        if not np.isfinite(length) or length < max(8, width * 0.012):
            return None, None, "Move closer to the camera"
        axis = axis / length
        vertical = np.array([-axis[1], axis[0]])
        aperture = abs((xy(lids[1]) - xy(lids[0])) @ vertical) / length
        if not np.isfinite(aperture) or aperture < 0.09:
            return None, None, "Eyes closed or partly obscured"
        center = np.mean([xy(i) for i in iris], axis=0)
        relative = center - (a + b) / 2
        horizontal = float(relative @ axis / length)
        down = float(relative @ vertical / length)
        if not np.isfinite(horizontal + down) or abs(horizontal) > 0.65 or abs(down) > 0.5:
            return None, None, "Iris landmarks uncertain"
        eyes.append((horizontal, down, (a + b) / 2))
    left, right = sorted(eyes, key=lambda item: item[2][0])
    span = np.linalg.norm(right[2] - left[2])
    if span < width * 0.03:
        return None, None, "Face too small"
    middle = (left[2] + right[2]) / 2
    head = np.array([middle[0] / width, middle[1] / height, span / width,
                     (xy(1)[0] - middle[0]) / span])
    feature = np.array([(left[0] + right[0]) / 2, (left[1] + right[1]) / 2, 1.0])
    if not np.all(np.isfinite(head)):
        return None, None, "Face position uncertain"
    return feature, head, "Eyes visible"


def head_matches(head, reference):
    if head is None or reference is None:
        return False
    return (np.max(abs(head[:2] - reference[:2])) <= 0.10
            and 0.75 <= head[2] / max(reference[2], 0.001) <= 1.33
            and abs(head[3] - reference[3]) <= 0.18)


def summarize(frames, total):
    if len(frames) < 10 or total < 10 or len(frames) / total < 0.65:
        raise ValueError("Too few clear eye frames. Improve lighting and keep both eyes visible.")
    features = np.asarray([f for f, _ in frames])
    heads = np.asarray([h for _, h in frames])
    middle = np.median(features, axis=0)
    head = np.median(heads, axis=0)
    noise = np.percentile(abs(features[:, :2] - middle[:2]), 75, axis=0)
    if np.percentile(np.linalg.norm(heads[:, :2] - head[:2], axis=1), 75) > 0.055:
        raise ValueError("Your head moved during capture. Repeat with a comfortable, steady position.")
    return middle, head, noise


class GazeMapping:
    def __init__(self, center, scale, weights, degree):
        self.center, self.scale, self.weights, self.degree = center, scale, weights, degree

    @staticmethod
    def design(values, center, scale, degree):
        u, v = ((np.atleast_2d(values)[:, :2] - center) / scale).T
        columns = [np.ones_like(u), u, v]
        if degree == 2:
            columns += [u * u, u * v, v * v]
        return np.column_stack(columns)

    @classmethod
    def fit(cls, values, targets, degree):
        center = np.mean(values[:, :2], axis=0)
        scale = np.maximum(np.std(values[:, :2], axis=0), 1e-6)
        design = cls.design(values, center, scale, degree)
        penalty = [0, 0.02, 0.02] + ([2.0, 2.0, 2.0] if degree == 2 else [])
        weights = np.linalg.solve(design.T @ design + np.diag(penalty), design.T @ targets)
        return cls(center, scale, weights, degree)

    def predict(self, values):
        return self.design(values, self.center, self.scale, self.degree) @ self.weights


def choose_mapping(values, targets):
    errors = {}
    for degree in (1, 2):
        held_out = []
        for i in range(len(values)):
            keep = np.arange(len(values)) != i
            model = GazeMapping.fit(values[keep], targets[keep], degree)
            held_out.append(float(np.linalg.norm(model.predict(values[i])[0] - targets[i])))
        errors[degree] = np.asarray(held_out)
    linear, quadratic = errors[1], errors[2]
    rms = lambda e: float(np.sqrt(np.mean(e ** 2)))
    degree = 2 if rms(quadratic) < 0.9 * rms(linear) and max(quadratic) <= 1.1 * max(linear) else 1
    return GazeMapping.fit(values, targets, degree), rms(errors[degree])


class Calibration:
    def __init__(self):
        self.training = {}
        self.validation = {}
        self.model = None
        self.reference = None
        self.passed = False
        self.report = None

    def add(self, phase, index, frames, total):
        sample = summarize(frames, total)
        if phase == "train":
            self.training[index] = sample
            self.model = None
            self.passed = False
            self.validation.clear()
        else:
            self.passed = False
            self.validation[index] = (*sample, frames)

    def fit(self):
        if set(self.training) != set(range(len(TRAIN_TARGETS))):
            raise ValueError("Complete all nine calibration targets first.")
        samples = [self.training[i] for i in range(len(TRAIN_TARGETS))]
        x = np.array([s[0] for s in samples])
        heads = np.array([s[1] for s in samples])
        reference = np.median(heads, axis=0)
        if not all(head_matches(h, reference) for h in heads):
            raise ValueError("Your head position changed across targets. Repeat calibration.")
        noise = np.median([s[2] for s in samples], axis=0)
        scale = np.std(x[:, :2], axis=0)
        if np.any(scale < np.maximum(0.004, noise * 2)):
            raise ValueError("Eye movements could not be separated from frame noise. Repeat calibration.")
        z = np.column_stack(((x[:, :2] - x[:, :2].mean(axis=0)) / scale, np.ones(len(x))))
        singular = np.linalg.svd(z, compute_uv=False)
        if singular[-1] / singular[0] < 0.06:
            raise ValueError("Horizontal and vertical movements were too similar. Repeat calibration.")
        target = np.asarray(TRAIN_TARGETS)
        model, validation_error = choose_mapping(x, target)
        error = float(np.sqrt(np.mean((model.predict(x) - target) ** 2)))
        if error > 0.16 or validation_error > 0.30:
            raise ValueError("Calibration targets could not be distinguished reliably. Repeat calibration.")
        self.model, self.reference, self.passed = model, reference, False
        self.report = {"fit_error": round(error, 3), "held_out_error": round(validation_error, 3),
                       "model": "quadratic" if model.degree == 2 else "linear"}
        return self.report

    def predict(self, feature, head):
        if self.model is None or not head_matches(head, self.reference):
            return None
        return self.model.predict(feature)[0]

    def validate(self):
        if self.model is None or set(self.validation) != set(range(len(VALIDATION_TARGETS))):
            raise ValueError("Complete all eight independent check targets first.")
        results = []
        for i, (x, head, _, frames) in sorted(self.validation.items()):
            point = self.predict(x, head)
            x0, x1, y0, y1 = REGIONS[i]
            hit = point is not None and x0 <= point[0] <= x1 and y0 <= point[1] <= y1
            hits = 0
            for feature, frame_head in frames:
                p = self.predict(feature, frame_head)
                if p is not None and x0 <= p[0] <= x1 and y0 <= p[1] <= y1:
                    hits += 1
            fraction = hits / max(1, len(frames))
            results.append({"target": VALIDATION_NAMES[i], "passed": bool(hit and fraction >= 0.8),
                            "in_region": round(fraction, 2)})
        self.passed = all(r["passed"] for r in results)
        self.report = {**(self.report or {}), "passed": self.passed, "targets": results}
        return self.report
