import asyncio
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from uuid import uuid4

import care_workflow
import face_monitor_api
from main import app
from auth import require_nurse


async def request(method, path, data=None):
    payload = json.dumps(data).encode() if data is not None else b""
    messages = []
    received = False

    async def receive():
        nonlocal received
        if received:
            return {"type": "http.disconnect"}
        received = True
        return {"type": "http.request", "body": payload, "more_body": False}

    async def send(message):
        messages.append(message)

    scope = {
        "type": "http", "asgi": {"version": "3.0"}, "http_version": "1.1",
        "method": method, "scheme": "http", "path": path, "raw_path": path.encode(),
        "query_string": b"", "headers": [(b"content-type", b"application/json")],
        "client": ("127.0.0.1", 12345), "server": ("test", 80),
    }
    await app(scope, receive, send)
    status = next(m["status"] for m in messages if m["type"] == "http.response.start")
    body = b"".join(m.get("body", b"") for m in messages if m["type"] == "http.response.body")
    return status, json.loads(body)


class NurseDashboardTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        root = Path(self.temp.name)
        self.db_patch = patch.object(care_workflow, "DB", root / "test.db")
        self.legacy_patch = patch.object(care_workflow, "LEGACY_DB", root / "absent.db")
        self.db_patch.start()
        self.legacy_patch.start()
        self.nurse_override = lambda: {"role": "nurse"}
        app.dependency_overrides[require_nurse] = self.nurse_override

    def tearDown(self):
        app.dependency_overrides.pop(require_nurse, None)
        self.legacy_patch.stop()
        self.db_patch.stop()
        self.temp.cleanup()

    def call(self, method, path, data=None, expected=200):
        status, result = asyncio.run(request(method, path, data))
        self.assertEqual(status, expected, result)
        return result

    def test_nurse_dashboard_requires_authentication(self):
        app.dependency_overrides.pop(require_nurse, None)
        try:
            self.call("GET", "/care/nurse-operations/dashboard", expected=401)
        finally:
            app.dependency_overrides[require_nurse] = self.nurse_override
    def test_request_coordination_and_metrics(self):
        row = self.call("POST", "/care/requests", {
            "submission": str(uuid4()), "patient_id": 1, "need": "help",
            "source": "manual", "confirmed": True
        }, 201)
        base = "/care/nurse-operations"
        self.call("POST", base + "/assignments/1", {"nurse": "Test nurse"})
        self.call("POST", base + "/handovers", {"author": "Test nurse", "note": "Shift handover"})
        snapshot = self.call("GET", base + "/dashboard")
        self.assertFalse(snapshot["errors"])
        self.assertEqual(snapshot["operations"]["outstanding"], 1)
        self.assertEqual(snapshot["operations"]["assignments"][0]["nurse"], "Test nurse")
        self.assertEqual(snapshot["queue"]["requests"][0]["id"], row["id"])
        path = "/care/requests/" + str(row["id"]) + "/transition"
        self.call("POST", path, {"version": 1, "status": "acknowledged"})
        self.call("POST", path, {"version": 2, "status": "resolved"})
        snapshot = self.call("GET", base + "/dashboard")
        self.assertEqual(snapshot["operations"]["outstanding"], 0)
        self.assertEqual(snapshot["operations"]["ack_samples"], 1)
        self.assertEqual(snapshot["operations"]["resolution_samples"], 1)
        self.assertEqual(sum(s["count"] for s in snapshot["operations"]["shifts"]), 1)
        timeline = self.call("GET", base + "/patients/1/timeline")
        self.assertEqual(len(timeline), 4)
        self.assertEqual(len(snapshot["operations"]["handovers"]), 1)

    def test_review_and_partial_failure(self):
        base = "/care/nurse-operations"
        self.call("GET", base + "/dashboard")
        db = care_workflow.connect()
        try:
            with db:
                db.execute("""INSERT INTO face_monitor_alerts
                    (id,patient_id,patient_code,level,reason,created) VALUES(?,?,?,?,?,?)""",
                    ("test-alert", 1, "BED-204", "check", "test observation", care_workflow.now()))
        finally:
            db.close()
        self.call("POST", base + "/reviews", {
            "kind": "face", "alert_id": "test-alert", "outcome": "false_alert", "reviewer": "Test nurse"
        })
        snapshot = self.call("GET", base + "/dashboard")
        self.assertEqual(snapshot["operations"]["false_alerts"], 1)
        self.assertEqual(snapshot["operations"]["review_candidates"][0]["outcome"], "false_alert")
        self.assertEqual(snapshot["queue"]["face"][0]["id"], "test-alert")
        self.call("POST", base + "/reviews", {
            "kind": "face", "alert_id": "missing", "outcome": "false_alert", "reviewer": "Test nurse"
        }, 404)
        with patch.object(face_monitor_api, "list_nurse_alerts", side_effect=RuntimeError("test failure")):
            snapshot = self.call("GET", base + "/dashboard")
        self.assertTrue(snapshot["errors"]["face"])
        self.assertIsNotNone(snapshot["operations"])


    def test_assignment_conflicts_and_patient_handover(self):
        base = "/care/nurse-operations"
        self.call("POST", base + "/assignments/1", {"nurse": "First", "expected_updated": ""})
        self.call("POST", base + "/assignments/1", {"nurse": "Stale", "expected_updated": ""}, 409)
        snapshot = self.call("GET", base + "/dashboard")
        assignment = snapshot["operations"]["assignments"][0]
        self.call("POST", base + "/assignments/1", {"nurse": "Second", "expected_updated": assignment["updated"]})
        self.call("POST", base + "/handovers", {"author": "Test", "note": "Review", "patient_id": 1})
        self.call("POST", base + "/handovers", {"author": "Test", "note": "Invalid", "patient_id": 99999}, 404)
        snapshot = self.call("GET", base + "/dashboard")
        note = snapshot["operations"]["handovers"][0]
        self.assertEqual(note["patient_id"], 1)
        self.assertTrue(note["shift_start"])
        self.assertEqual(snapshot["overview"]["active_monitor_sessions"], 0)
        self.assertEqual(len(self.call("GET", base + "/patients/1/timeline")), 3)
        self.assertEqual(self.call("GET", base + "/patients/2/timeline"), [])

    def test_review_conflict_and_care_timeline(self):
        base = "/care/nurse-operations"
        self.call("GET", base + "/dashboard")
        db = care_workflow.connect()
        try:
            with db:
                db.execute("""INSERT INTO face_monitor_alerts
                    (id,patient_id,patient_code,level,reason,created) VALUES(?,?,?,?,?,?)""",
                    ("review-test", 1, "BED-204", "check", "observation", care_workflow.now()))
        finally:
            db.close()
        review = {"kind": "face", "alert_id": "review-test", "outcome": "false_alert",
                  "reviewer": "Test", "expected_updated": ""}
        self.call("POST", base + "/reviews", review)
        self.call("POST", base + "/reviews", review, 409)
        self.call("POST", "/care/workspace/patients/2/progress", {"status": "in_progress", "version": 0})
        rows = self.call("GET", base + "/patients/2/timeline")
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0]["source"], "Care workspace")
        self.assertTrue(all(row["patient_id"] == 2 for row in rows))
        self.assertTrue(all(row["patient_id"] == 1 for row in self.call("GET", base + "/patients/1/timeline")))


if __name__ == "__main__":
    unittest.main()
