import asyncio
import json
import tempfile
import unittest
from contextlib import closing
from pathlib import Path
from unittest.mock import patch
from uuid import uuid4

from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

import care_workflow
from auth import get_current_user
from database import Base, get_db
from main import app
from models import GuardianPatient, Patient, User


class GuardianWorkspaceTests(unittest.TestCase):
    def test_linked_patient_updates(self):
        with tempfile.TemporaryDirectory() as folder:
            engine = create_engine("sqlite:///" + str(Path(folder) / "accounts.db"))
            Base.metadata.create_all(engine)
            session = sessionmaker(bind=engine)()
            guardian = User(name="Guardian", email="test", role="guardian", password_hash="sample")
            patient = Patient(name="Linked patient")
            session.add_all([guardian, patient])
            session.flush()
            session.add(GuardianPatient(guardian_id=guardian.id, patient_id=patient.id))
            session.commit()
            try:
                with patch.object(care_workflow, "DB", Path(folder) / "care.db"), patch.object(care_workflow, "LEGACY_DB", Path(folder) / "accounts.db"):
                    with closing(care_workflow.connect()) as care:
                        pid = care.execute("SELECT id FROM patients WHERE source='caretrace' AND source_patient_id=?", (patient.id,)).fetchone()[0]
                    care_workflow.create(care_workflow.Submission(submission=uuid4(), patient_id=pid, need="water", source="manual", confirmed=True))
                    app.dependency_overrides[get_current_user] = lambda: guardian
                    app.dependency_overrides[get_db] = lambda: session
                    async def fetch():
                        messages = []
                        async def receive():
                            return {"type": "http.request", "body": b"", "more_body": False}
                        async def send(message):
                            messages.append(message)
                        await app({"type": "http", "asgi": {"version": "3.0"}, "http_version": "1.1", "method": "GET", "scheme": "http", "path": "/care/guardian/workspace", "raw_path": b"/care/guardian/workspace", "query_string": b"", "headers": [], "client": ("test", 1), "server": ("test", 80)}, receive, send)
                        return next(m["status"] for m in messages if m["type"] == "http.response.start"), json.loads(b"".join(m.get("body", b"") for m in messages if m["type"] == "http.response.body"))
                    status, result = asyncio.run(fetch())
                    self.assertEqual(status, 200)
                    self.assertEqual(result["patients"][0]["name"], "Linked patient")
                    self.assertEqual(result["patients"][0]["requests"][0]["need"], "water")
            finally:
                app.dependency_overrides.pop(get_current_user, None)
                app.dependency_overrides.pop(get_db, None)
                session.close()
                engine.dispose()
