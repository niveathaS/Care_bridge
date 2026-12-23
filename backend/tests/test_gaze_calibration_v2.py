import unittest
from types import SimpleNamespace
import numpy as np
from gaze_calibration_v2 import Calibration, TRAIN_TARGETS, VALIDATION_TARGETS, measure, head_matches, choose_mapping


HEAD = np.array([.5, .4, .24, .01])


def frames_for(point, head=HEAD):
    x, y = point
    feature = np.array([.1 * (x - .5), .1 * (y - .5), 1.0])
    return [(feature.copy(), head.copy()) for _ in range(30)]


class CalibrationTests(unittest.TestCase):
    def trained(self):
        calibration = Calibration()
        for i, point in enumerate(TRAIN_TARGETS):
            calibration.add("train", i, frames_for(point), 30)
        calibration.fit()
        return calibration

    def test_independent_checks_pass(self):
        calibration = self.trained()
        for i, point in enumerate(VALIDATION_TARGETS):
            calibration.add("validate", i, frames_for(point), 30)
        self.assertTrue(calibration.validate()["passed"])
        self.assertTrue(calibration.passed)

    def test_wrong_check_and_head_change_fail(self):
        calibration = self.trained()
        for i, point in enumerate(VALIDATION_TARGETS):
            sample = frames_for(VALIDATION_TARGETS[1] if i == 0 else point)
            calibration.add("validate", i, sample, 30)
        self.assertFalse(calibration.validate()["passed"])
        self.assertFalse(head_matches(np.array([.8, .4, .24, .01]), HEAD))
        self.assertIsNone(calibration.predict(np.array([0., 0., 1.]), np.array([.8, .4, .24, .01])))

    def test_rejects_unusable_or_indistinguishable_samples(self):
        calibration = Calibration()
        with self.assertRaises(ValueError):
            calibration.add("train", 0, frames_for((.5, .5))[:5], 30)
        for i in range(5):
            calibration.add("train", i, frames_for((.5, .5)), 30)
        with self.assertRaises(ValueError):
            calibration.fit()

    def test_quadratic_only_when_held_out_targets_improve(self):
        values = np.array([[x, y, 1.] for x in [-1., 0., 1.] for y in [-1., 0., 1.]])
        x, y = values[:, 0], values[:, 1]
        linear = np.column_stack((x, y))
        model, _ = choose_mapping(values, linear)
        self.assertEqual(model.degree, 1)
        curved = np.column_stack((x + .8 * x * x, y + .7 * x * y))
        model, error = choose_mapping(values, curved)
        self.assertEqual(model.degree, 2)
        self.assertLess(error, .5)

    def test_eye_measurement_rejects_closed_eyes(self):
        face = [SimpleNamespace(x=.5, y=.5) for _ in range(478)]
        for index, x, y in [(33,.35,.4),(133,.45,.4),(159,.4,.385),(145,.4,.415),
                            (362,.55,.4),(263,.65,.4),(386,.6,.385),(374,.6,.415),(1,.5,.48)]:
            face[index] = SimpleNamespace(x=x, y=y)
        for i in range(468, 473):
            face[i] = SimpleNamespace(x=.4, y=.4)
        for i in range(473, 478):
            face[i] = SimpleNamespace(x=.6, y=.4)
        feature, head, quality = measure(face, 640, 480)
        self.assertIsNotNone(feature)
        self.assertIsNotNone(head)
        face[145] = SimpleNamespace(x=.4, y=.385)
        self.assertIsNone(measure(face, 640, 480)[0])


if __name__ == "__main__":
    unittest.main()
