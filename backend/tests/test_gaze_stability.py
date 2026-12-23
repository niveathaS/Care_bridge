import unittest
import numpy as np
from gaze_stability import GazeFilter, fit_gaze

class GazeTests(unittest.TestCase):
    def test_stable_points_and_reset(self):
        f = GazeFilter()
        for i in range(12):
            p = f.update([.3 + (i % 2) * .01, .2], 1 + i * .04)
        self.assertIsNotNone(p)
        self.assertLess(abs(p[0] - .305), .02)
        f.reset()
        self.assertIsNone(f.update([.3, .2], 5))

    def test_calibration(self):
        targets = [( .15,.15),(.85,.15),(.5,.5),(.15,.85),(.85,.85)]
        features = [[x * .1 + .45, y * .1 + .35, 1] for x,y in targets]
        fit = fit_gaze(features, targets)
        self.assertTrue(np.allclose(np.asarray(features) @ fit, targets))

    def test_indistinguishable_targets(self):
        with self.assertRaises(ValueError):
            fit_gaze([[.5,.5,1]] * 5, [( .15,.15),(.85,.15),(.5,.5),(.15,.85),(.85,.85)])

if __name__ == "__main__":
    unittest.main()
