import tempfile
import unittest
from pathlib import Path
from uuid import uuid4

from fastapi import HTTPException
from pydantic import ValidationError
import care_workflow
import observation_alerts as alerts


class ObservationTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.original_db = care_workflow.DB
        care_workflow.DB = Path(self.temp.name) / "test.db"

    def tearDown(self):
        care_workflow.DB = self.original_db
        self.temp.cleanup()

    def observation(self, **values):
        data = dict(event_id=uuid4(), patient_id=1, mode="simulation", kind="facial_grimace", quality="usable")
        data.update(values)
        return alerts.Observation(**data)

    def test_observation_creates_explainable_review_and_retries_are_idempotent(self):
        observation = self.observation()
        first = alerts.record_observation(observation)
        self.assertEqual(first, alerts.record_observation(observation))
        detail = alerts.get_alert(first["alert_id"])
        self.assertEqual(detail["observation_count"], 1)
        self.assertFalse(detail["patient_confirmed"])
        self.assertEqual(detail["category"], "observation_review")
        self.assertIn("simulated", detail["reason"])
        with self.assertRaises(HTTPException) as error:
            alerts.record_observation(self.observation(event_id=observation.event_id, patient_id=2))
        self.assertEqual(error.exception.status_code, 409)

    def test_uncertain_and_unavailable_signals(self):
        uncertain = alerts.record_observation(self.observation(quality="uncertain"))
        self.assertIsNone(uncertain["alert_id"])
        unavailable = alerts.record_observation(self.observation(kind="camera_unavailable", quality="unavailable"))
        self.assertEqual(alerts.get_alert(unavailable["alert_id"])["category"], "monitoring_issue")
        with self.assertRaises(ValidationError):
            self.observation(kind="camera_unavailable", quality="usable")
        with self.assertRaises(ValidationError):
            self.observation(mode="live")

    def test_grouping_reopen_and_resolution(self):
        first = alerts.record_observation(self.observation())
        alert_id = first["alert_id"]
        detail = alerts.get_alert(alert_id)
        acknowledged = alerts.change_alert(alert_id, alerts.AlertChange(status="acknowledged", version=detail["version"]))
        second = alerts.record_observation(self.observation())
        self.assertEqual(second["alert_id"], alert_id)
        reopened = alerts.get_alert(alert_id)
        self.assertEqual(reopened["status"], "pending")
        self.assertEqual(reopened["observation_count"], 2)
        self.assertEqual(reopened["history"][-1]["action"], "reopened")
        with self.assertRaises(HTTPException) as error:
            alerts.change_alert(alert_id, alerts.AlertChange(status="resolved", version=acknowledged["version"]))
        self.assertEqual(error.exception.status_code, 409)
        acknowledged = alerts.change_alert(alert_id, alerts.AlertChange(status="acknowledged", version=reopened["version"]))
        resolved = alerts.change_alert(alert_id, alerts.AlertChange(status="resolved", version=acknowledged["version"]))
        self.assertEqual(resolved["status"], "resolved")
        self.assertNotEqual(alerts.record_observation(self.observation())["alert_id"], alert_id)

    def test_patient_isolation(self):
        alerts.record_observation(self.observation())
        alerts.record_observation(self.observation(patient_id=2))
        self.assertEqual(len(alerts.list_alerts(patient_id=1)), 1)
        with self.assertRaises(HTTPException) as error:
            alerts.record_observation(self.observation(patient_id=999))
        self.assertEqual(error.exception.status_code, 404)


if __name__ == "__main__":
    unittest.main()
