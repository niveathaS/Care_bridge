"""Gaze smoothing and calibration checks for the local development board."""
from collections import deque
import time
import numpy as np


def fit_gaze(features, targets):
    x = np.asarray(features, dtype=float)
    y = np.asarray(targets, dtype=float)
    if x.shape != (5, 3) or y.shape != (5, 2) or not np.all(np.isfinite(x)):
        raise ValueError("Capture all five targets again.")
    fit, _, rank, _ = np.linalg.lstsq(x, y, rcond=None)
    if rank < 3:
        raise ValueError("Eye measurements were too similar. Repeat calibration.")
    errors = []
    for i in range(5):
        keep = np.arange(5) != i
        trial, _, trial_rank, _ = np.linalg.lstsq(x[keep], y[keep], rcond=None)
        if trial_rank < 3:
            raise ValueError("Calibration could not distinguish targets. Try again.")
        errors.append(x[i] @ trial - y[i])
    validation_error = float(np.sqrt(np.mean(np.square(errors))))
    training_error = float(np.sqrt(np.mean(np.square(x @ fit - y))))
    if not np.isfinite(validation_error) or training_error > .14 or validation_error > .23:
        raise ValueError(f"Calibration could not distinguish the targets reliably (fit {training_error:.2f}, validation {validation_error:.2f}). Try automatic capture with steady lighting, or use manual controls.")
    return fit


class GazeFilter:
    """Time-window median and speed-adaptive smoothing in normalized board coordinates."""
    def __init__(self):
        self.reset()

    def reset(self):
        self.points = deque(maxlen=12)
        self.smoothed = None
        self.last_time = None

    def update(self, point, now=None):
        now = time.monotonic() if now is None else now
        p = np.asarray(point, dtype=float)
        if p.shape != (2,) or not np.all(np.isfinite(p)) or np.any(p < -.08) or np.any(p > 1.08):
            self.reset()
            return None
        if self.last_time is not None and (now < self.last_time or now - self.last_time > .45):
            self.reset()
        previous_time = self.last_time
        self.last_time = now
        self.points.append((now, np.clip(p, 0, 1)))
        while self.points and now - self.points[0][0] > .32:
            self.points.popleft()
        if len(self.points) < 3:
            return None
        values = np.asarray([value for _, value in self.points])
        median = np.median(values, axis=0)
        spread = np.percentile(np.linalg.norm(values - median, axis=1), 75)
        if spread > .16:
            self.smoothed = None
            return None
        if self.smoothed is None:
            self.smoothed = median
        else:
            dt = max(.001, min(.45, now - previous_time))
            speed = np.linalg.norm(median - self.smoothed) / dt
            tau = .22 - .14 * min(1.0, speed / 2.0)
            alpha = 1 - np.exp(-dt / tau)
            self.smoothed = self.smoothed + alpha * (median - self.smoothed)
        return self.smoothed.tolist()
