import unittest
from types import SimpleNamespace

import numpy as np

from gaze_tracking_v3 import (Calibration, EYES, ExpressionMonitor, GazeFilter, Observation,
                              TRAIN_TARGETS, VALIDATION_NAMES, VALIDATION_ORDER,
                              VALIDATION_TARGETS, measure, usable_eyes)

HEAD = np.array([.5, .4, .24, .01])


def observation(point, opening=(.15, .15)):
    x, y = np.asarray(point) - .5
    vector = np.array([x, y, x*x, y*y, x*y, x, y, 0, 0, 0, 0, 0, 0])
    return Observation(np.array(opening), np.tile(vector, (3, 1)))


def frames(point, opening=(.15, .15)):
    return [(observation(point, opening), HEAD.copy()) for _ in range(25)]


class TrackingTests(unittest.TestCase):
    def test_portal_targets_match_the_cmd_sequence(self):
        self.assertEqual(len(TRAIN_TARGETS), 19)
        self.assertEqual(len(VALIDATION_TARGETS), 6)
        self.assertEqual(VALIDATION_ORDER, (0, 3, 1, 4, 2, 5))
        self.assertEqual(VALIDATION_NAMES,
                         ["Water", "Position", "Emergency", "Toilet", "Discomfort", "Hunger"])

    def test_face_monitor_reports_observed_movement_after_hold(self):
        monitor = ExpressionMonitor({})
        movement = {"browDownLeft": .8, "browDownRight": .8}
        self.assertEqual(monitor.update(movement, 0)["label"], "NORMAL")
        result = monitor.update(movement, 1.1)
        self.assertEqual(result["label"], "TENSE")
        self.assertIn("brow lowered", result["movements"])

    def trained(self):
        calibration = Calibration()
        for i, point in enumerate(TRAIN_TARGETS):
            calibration.add('train', i, frames(point), 25)
        calibration.fit()
        return calibration

    def test_tightened_and_single_eye_can_be_used(self):
        self.assertEqual(usable_eyes(np.array([.04, 0]), np.array([.2, .2])).tolist(), [True, False])
        calibration = self.trained()
        point = TRAIN_TARGETS[3]
        self.assertIsNotNone(calibration.predict(observation(point, (.04, .04)), HEAD))
        self.assertIsNone(calibration.predict(observation(point, (0, 0)), HEAD))
        self.assertIsNone(calibration.predict(observation(point), np.array([.9, .4, .24, .01])))

    def test_independent_validation_is_required(self):
        calibration = self.trained()
        self.assertFalse(calibration.passed)
        for i, point in enumerate(VALIDATION_TARGETS):
            calibration.add('validate', i, frames(point, (.04, .04)), 25)
        self.assertTrue(calibration.validate()['passed'])

    def test_unclear_samples_do_not_pass(self):
        calibration = Calibration()
        with self.assertRaises(ValueError):
            calibration.add('train', 0, frames(TRAIN_TARGETS[0], (0, 0)), 25)

    def test_filter_does_not_return_stale_gaze(self):
        smoothing = GazeFilter()
        smoothing.update([.2, .3], 1)
        self.assertIsNone(smoothing.update([float('nan'), .2], 1.1))
        self.assertEqual(smoothing.update([.8, .7], 1.2), [.8, .7])

    def test_measure_uses_lid_geometry_without_blink_threshold(self):
        points = [SimpleNamespace(x=0., y=0.) for _ in range(478)]
        for spec, start in zip(EYES, (.1, .5)):
            a, b, upper, lower, iris = spec
            points[a], points[b] = SimpleNamespace(x=start, y=.4), SimpleNamespace(x=start+.2, y=.4)
            for j, x in enumerate((start+.06, start+.14)):
                points[upper[j]] = SimpleNamespace(x=x, y=.395)
                points[lower[j]] = SimpleNamespace(x=x, y=.405)
            points[iris] = SimpleNamespace(x=start+.1, y=.4)
        shapes = {f'eyeLook{d}{s}': 0. for d in ('In', 'Out', 'Up', 'Down') for s in ('Left', 'Right')}
        shapes.update(eyeBlinkLeft=.95, eyeBlinkRight=.95)
        obs, head, _ = measure(points, 640, 480, np.eye(4), shapes)
        self.assertIsNotNone(obs)
        self.assertTrue(np.all(obs.opening > 0))
        self.assertTrue(np.all(np.isfinite(head)))


if __name__ == '__main__':
    unittest.main()
