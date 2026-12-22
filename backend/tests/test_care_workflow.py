import tempfile
import unittest
from pathlib import Path
from uuid import uuid4
import care_workflow as care

class WorkflowTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.old = care.DB
        care.DB = Path(self.temp.name) / "test.db"

    def tearDown(self):
        care.DB = self.old
        self.temp.cleanup()

    def test_emergency_for_each_sample_patient(self):
        for patient in care.patients():
            payload = care.Submission(submission=uuid4(), patient_id=patient["id"], need="help", source="manual", confirmed=True)
            request = care.create(payload)
            self.assertEqual(request["need"], "help")
            self.assertEqual(request["status"], "pending")
            self.assertEqual(request["name"], patient["name"])
            self.assertEqual(care.create(payload)["id"], request["id"])
            self.assertIn(request["id"], [row["id"] for row in care.requests()])

    def test_lifecycle(self):
        payload = care.Submission(submission=uuid4(), patient_id=1, need="water", source="manual", confirmed=True)
        first = care.create(payload)
        self.assertEqual(care.create(payload)["id"], first["id"])
        ack = care.transition(first["id"], care.Change(status="acknowledged", version=1))
        care.transition(first["id"], care.Change(status="resolved", version=ack["version"]))
        self.assertEqual(len(care.history(first["id"])), 3)

if __name__ == "__main__":
    unittest.main()
