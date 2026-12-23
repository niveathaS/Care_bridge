import unittest
from gaze_switch import fit_switch, SwitchFilter

class SwitchTests(unittest.TestCase):
    def test_center_right_and_rearm_signal(self):
        model = fit_switch({0:[.48], 1:[.56], 2:[.481], 3:[.559]})
        f = SwitchFilter()
        for _ in range(7): signal = f.update(.48, model)
        self.assertEqual(signal, "center")
        for _ in range(7): signal = f.update(.56, model)
        self.assertEqual(signal, "right")
        f.reset()
        self.assertEqual(f.update(.56, model), "uncertain")

    def test_rejects_indistinguishable(self):
        with self.assertRaises(ValueError):
            fit_switch({i:[.5] for i in range(4)})

    def test_mirrored_direction(self):
        model = fit_switch({0:[.55], 1:[.45], 2:[.55], 3:[.45]})
        f = SwitchFilter()
        for _ in range(7): signal = f.update(.45, model)
        self.assertEqual(signal, "right")
