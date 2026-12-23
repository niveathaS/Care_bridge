import tempfile
import unittest
from pathlib import Path
from fastapi import HTTPException
import care_workflow
import care_workspace as workspace


class WorkspaceTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.original_db = care_workflow.DB
        care_workflow.DB = Path(self.temp.name) / "workspace.db"

    def tearDown(self):
        care_workflow.DB = self.original_db
        self.temp.cleanup()

    def test_progress_persists_and_is_patient_specific(self):
        initial = workspace.overview(1)
        self.assertEqual(initial["progress"]["status"], "not_recorded")
        result = workspace.update_progress(1, workspace.ProgressChange(status="in_progress", version=0))
        self.assertEqual(result["progress"]["version"], 1)
        self.assertEqual(workspace.overview(1)["progress"]["status"], "in_progress")
        self.assertEqual(workspace.overview(2)["progress"]["status"], "not_recorded")
        self.assertEqual(result["events"][0]["value"], "in_progress")
        with self.assertRaises(HTTPException) as error:
            workspace.update_progress(1, workspace.ProgressChange(status="completed", version=0))
        self.assertEqual(error.exception.status_code, 409)

    def test_checklist_persists_and_rejects_stale_updates(self):
        day = workspace.overview(1)["day"]
        change = workspace.ChecklistChange(day=day, completed=True, version=0)
        result = workspace.update_checklist(1, "handoff", change)
        self.assertTrue(next(item for item in result["checklist"] if item["id"] == "handoff")["completed"])
        self.assertFalse(next(item for item in workspace.overview(2)["checklist"] if item["id"] == "handoff")["completed"])
        with self.assertRaises(HTTPException) as error:
            workspace.update_checklist(1, "handoff", change)
        self.assertEqual(error.exception.status_code, 409)
        with self.assertRaises(HTTPException) as error:
            workspace.update_checklist(1, "handoff", workspace.ChecklistChange(day="2000-01-01", completed=True, version=0))
        self.assertEqual(error.exception.status_code, 409)

    def test_medication_review_persists_without_changing_other_patients(self):
        change = workspace.MedicationReviewChange(status="review_requested", version=0)
        result = workspace.update_medication_review(1, change)
        self.assertEqual(result["medication_review"]["version"], 1)
        self.assertEqual(workspace.overview(1)["medication_review"]["status"], "review_requested")
        self.assertEqual(workspace.overview(2)["medication_review"]["status"], "not_recorded")
        self.assertEqual(result["events"][0]["kind"], "medication_review")
        with self.assertRaises(HTTPException) as error:
            workspace.update_medication_review(1, change)
        self.assertEqual(error.exception.status_code, 409)

    def test_unknown_patient_and_item(self):
        with self.assertRaises(HTTPException) as error:
            workspace.overview(9999)
        self.assertEqual(error.exception.status_code, 404)
        with self.assertRaises(HTTPException) as error:
            workspace.update_checklist(1, "unknown", workspace.ChecklistChange(day=workspace.day_utc(), completed=True, version=0))
        self.assertEqual(error.exception.status_code, 404)


if __name__ == "__main__":
    unittest.main()
