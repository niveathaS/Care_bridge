from contextlib import closing
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
import care_workflow
from noise_alerts import NoiseMonitor, record, list_noise_alerts, acknowledge, Acknowledge


class NoiseTests(unittest.TestCase):
    def test_sustained_threshold_and_rearm(self):
        monitor = NoiseMonitor(-20)
        for t in [0, .5, 1]:
            self.assertIsNone(monitor.update(-18, t))
        event = monitor.update(-17, 1.5)
        self.assertEqual(event["level"], -17)
        monitor.saved()
        self.assertIsNone(monitor.update(-12, 2))
        self.assertIsNone(monitor.update(-26, 2.5))
        self.assertIsNone(monitor.update(-26, 3))
        self.assertIsNone(monitor.update(-26, 3.5))
        for t in [4, 4.5, 5]:
            self.assertIsNone(monitor.update(-19, t))
        self.assertIsNotNone(monitor.update(-19, 5.5))

    def test_short_spikes_gaps_and_stale_status(self):
        monitor = NoiseMonitor()
        monitor.update(-10, 0)
        monitor.update(-40, .5)
        monitor.update(-10, 1)
        self.assertIsNone(monitor.update(-10, 4))
        self.assertFalse(monitor.status(7)["monitoring"])
        with self.assertRaises(ValueError):
            monitor.update(float("nan"), 5)

    def test_live_session_generates_one_review(self):
        import live_media as live
        from uuid import uuid4
        from fastapi import HTTPException
        with tempfile.TemporaryDirectory() as folder:
            with patch.object(care_workflow, "DB", Path(folder) / "test.db"):
                with closing(care_workflow.connect()):
                    pass
                session = uuid4()
                live.begin_session(1, session)
                try:
                    with self.assertRaises(HTTPException):
                        live.level_sample(session, live.LevelSample(dbfs=-10))
                    live.microphone(session, live.MicrophoneState(enabled=True))
                    with patch.object(live, "monotonic") as clock:
                        for t in [0, .5, 1, 1.5, 2, 2.5]:
                            clock.return_value = t
                            live.level_sample(session, live.LevelSample(dbfs=-12))
                    self.assertEqual(len(list_noise_alerts()), 1)
                    live.set_noise_threshold(session, live.NoiseThreshold(dbfs=-25))
                    self.assertEqual(live.session_status(1)["noise"]["threshold_dbfs"], -25)
                finally:
                    live.end_session(session)

    def test_persist_and_acknowledge(self):
        with tempfile.TemporaryDirectory() as folder:
            with patch.object(care_workflow, "DB", Path(folder) / "test.db"):
                monitor = NoiseMonitor()
                for t in [0, .5, 1]:
                    monitor.update(-15, t)
                event = monitor.update(-15, 1.5)
                record(1, "sample-session", event)
                record(1, "sample-session", event)
                rows = list_noise_alerts()
                self.assertEqual(len(rows), 1)
                self.assertEqual(rows[0]["patient_id"], 1)
                acknowledge(rows[0]["id"], Acknowledge())
                self.assertIsNotNone(list_noise_alerts()[0]["acknowledged"])


if __name__ == "__main__":
    unittest.main()
