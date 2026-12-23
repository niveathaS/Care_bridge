"""Binary gaze switch for guided scanning."""
from collections import deque
import numpy as np

def fit_switch(samples):
    values = np.array([samples[i][0] for i in range(4)], dtype=float)
    if not np.all(np.isfinite(values)):
        raise ValueError("Invalid eye measurements.")
    center = (values[0] + values[2]) / 2
    right = (values[1] + values[3]) / 2
    delta = right - center
    variation = max(abs(values[0]-values[2]), abs(values[1]-values[3])) / 2
    if abs(delta) < .025 or abs(delta) < 3 * variation:
        raise ValueError("Center and right gaze could not be distinguished. Try manual controls.")
    return float(center), float(delta)

class SwitchFilter:
    def __init__(self):
        self.values = deque(maxlen=7)

    def reset(self):
        self.values.clear()

    def update(self, value, model):
        if not np.isfinite(value):
            self.reset()
            return "uncertain"
        self.values.append(float(value))
        if len(self.values) < 5:
            return "uncertain"
        center, delta = model
        scaled = (np.asarray(self.values) - center) / delta
        median = float(np.median(scaled))
        if np.percentile(abs(scaled-median), 75) > .35 or not -.6 < median < 1.6:
            return "uncertain"
        if median < .28:
            return "center"
        if median > .72:
            return "right"
        return "uncertain"
