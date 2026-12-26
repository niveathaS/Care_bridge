from contextlib import closing
import tempfile
import unittest
from collections import Counter
from pathlib import Path
from unittest.mock import patch

import care_workflow
import face_monitor_api as face


class FaceMonitorAlertTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.old_db = care_workflow.DB
        care_workflow.DB = Path(self.temp.name) / "test.db"
        with closing(care_workflow.connect()):
            pass

    def tearDown(self):
        care_workflow.DB = self.old_db
        self.temp.cleanup()

    def test_alert_is_linked_to_patient_and_kept_after_acknowledgement(self):
        alert = {
            "level": "CHECK NOW", "reason": "GRIMACING", "score": 2,
            "feeling": "PAIN", "movements": ["brow lowered"], "duration_seconds": 3.0,
        }
        with patch.object(face, "connect", care_workflow.connect):
            face.store_nurse_alert("alert-1", 1, "BED-204", alert)
            rows = face.list_nurse_alerts()
            self.assertEqual(len(rows), 1)
            self.assertEqual(rows[0]["patient_id"], 1)
            self.assertEqual(rows[0]["name"], "Arun Kumar")
            self.assertEqual(rows[0]["reason"], "GRIMACING")
            self.assertEqual(rows[0]["movements"], ["brow lowered"])
            self.assertFalse(rows[0]["acknowledged"])

            result = face.acknowledge_from_nurse("alert-1")
            self.assertTrue(result["acknowledged"])
            rows = face.list_nurse_alerts()
            self.assertTrue(rows[0]["acknowledged"])

    def test_sustained_grimace_creates_a_check_now_alert(self):
        class FaceReading:
            state = "NORMAL"
            face_score = 2
            feeling = "PAIN"
            movements = ["brow lowered"]

        tracker_alerts = face.ft.Alerts()
        self.assertIsNone(tracker_alerts.update(FaceReading(), 0))
        self.assertIsNone(tracker_alerts.update(FaceReading(), 2.9))
        alert = tracker_alerts.update(FaceReading(), 3.0)
        self.assertEqual(alert["level"], "CHECK NOW")
        self.assertEqual(alert["reason"], "GRIMACING")
        self.assertEqual(face.ft.RULES[alert["reason"]][1], 3.0)

    def test_50_percent_pain_triggers_check_now_after_eleven_seconds(self):
        class FaceReading:
            state = "NORMAL"
            face_score = 1
            feeling = "PAIN"
            movements = []
            strengths = {"PAIN": .50}

        tracker_alerts = face.ft.Alerts()
        for timestamp in (0, 1, 2, 3, 4.9, 6, 8, 10.9):
            self.assertIsNone(tracker_alerts.update(FaceReading(), timestamp))
        alert = tracker_alerts.update(FaceReading(), 11.0)
        self.assertEqual(alert["level"], "CHECK NOW")
        self.assertEqual(alert["reason"], "PAIN >=50%")

    def test_pain_thresholds_fire_at_five_and_eighteen_continuous_seconds(self):
        class FaceReading:
            state = "NORMAL"
            face_score = 0
            feeling = "CALM"
            movements = []
            strengths = {"PAIN": .71}

        high = face.ft.Alerts()
        self.assertIsNone(high.update(FaceReading(), 0))
        self.assertIsNone(high.update(FaceReading(), 4.9))
        self.assertEqual(high.update(FaceReading(), 5)["reason"], "PAIN >70%")

        FaceReading.strengths = {"PAIN": .30}
        moderate = face.ft.Alerts()
        self.assertIsNone(moderate.update(FaceReading(), 0))
        self.assertIsNone(moderate.update(FaceReading(), 17.9))
        self.assertEqual(moderate.update(FaceReading(), 18)["reason"], "PAIN >=30%")

    def test_report_counts_above_threshold_meter_readings_as_pain_labels(self):
        report = face.ft.Session.__new__(face.ft.Session)
        report.patient = "BED-204"
        report.started = "2026-12-26 10:12"
        report.scores = Counter({0: 30, 1: 0, 2: 0, None: 0})
        report.looks = Counter({"CALM": 8, "PAIN": 22})
        report.pain_samples = 30
        report.pain_seconds = {30: 22, 50: 0, 70: 0}
        report.pain_longest = {30: 22, 50: 0, 70: 0}
        report.alerts, report.pairs, report.note = [], [], ""
        text = report.summary()
        self.assertIn("PAIN meter during visible-face samples:", text)
        self.assertIn(">=30%: 22 s (73%); longest consecutive: 22 s", text)
        self.assertIn("CALM                 0 min 08 s  (27%)", text)
        self.assertIn("PAIN                 0 min 22 s  (73%)", text)
        self.assertNotIn("RELAXED", text)

    def test_nurse_acknowledgement_stops_active_patient_alert(self):
        class FakeAlerts:
            active = {"id": "alert-2", "reason": "GRIMACING"}

            def answer(self, _now):
                self.active = None

        class FakeSession:
            answered_at = None

            def answered(self, now):
                self.answered_at = now

        fake_alerts = FakeAlerts()
        fake_session = FakeSession()
        with patch.object(face, "connect", care_workflow.connect), \
                patch.object(face, "alerts", fake_alerts), \
                patch.object(face, "session", fake_session), \
                patch.object(face, "active_alert_id", "alert-2"):
            face.store_nurse_alert("alert-2", 1, "BED-204", {
                "level": "CHECK NOW", "reason": "GRIMACING",
            })
            result = face.acknowledge_from_nurse("alert-2")

        self.assertTrue(result["acknowledged"])
        self.assertIsNone(fake_alerts.active)
        self.assertIsNotNone(fake_session.answered_at)

    def test_start_accepts_a_patient_record_id(self):
        class FakeThread:
            def __init__(self, *args, **kwargs):
                pass

            def start(self):
                pass

            def is_alive(self):
                return False

        with patch.object(face, "connect", care_workflow.connect), \
                patch.object(face, "threading") as mocked_threading, \
                patch.object(face, "worker", None), \
                patch.object(face, "patient_record_id", None), \
                patch.object(face, "patient_code", "TEST-01"):
            mocked_threading.Thread = FakeThread
            result = face.start(face.StartRequest(patient="BED-204", patient_id=1))
            self.assertEqual(face.patient_record_id, 1)

        self.assertTrue(result["started"])
        self.assertEqual(result["patient"], "BED-204")


if __name__ == "__main__":
    unittest.main()
