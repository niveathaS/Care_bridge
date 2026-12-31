"""Local care-coordination workspace for synthetic patient records."""
from contextlib import closing
from datetime import datetime, timezone
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field

from care_workflow import connect, now
from auth import require_nurse

router = APIRouter(prefix="/care/workspace")
Progress = Literal["not_recorded", "not_started", "in_progress", "completed"]
CHECKLIST = {
    "requests": "Review outstanding patient requests",
    "care_plan": "Review the current care plan with the team",
    "handoff": "Confirm handoff with the receiving team",
}


def day_utc():
    return datetime.now(timezone.utc).date().isoformat()


def initialize(db):
    db.executescript("""
        CREATE TABLE IF NOT EXISTS workspace_progress (
            patient_id INTEGER PRIMARY KEY REFERENCES patients(id),
            status TEXT NOT NULL, version INTEGER NOT NULL, updated TEXT NOT NULL
        );
        CREATE TABLE IF NOT EXISTS workspace_medication_review (
            patient_id INTEGER PRIMARY KEY REFERENCES patients(id),
            status TEXT NOT NULL, version INTEGER NOT NULL, updated TEXT NOT NULL
        );
        CREATE TABLE IF NOT EXISTS workspace_checklist (
            patient_id INTEGER REFERENCES patients(id), day TEXT, item TEXT,
            completed INTEGER NOT NULL, version INTEGER NOT NULL, updated TEXT NOT NULL,
            PRIMARY KEY (patient_id, day, item)
        );
        CREATE TABLE IF NOT EXISTS workspace_events (
            id INTEGER PRIMARY KEY, patient_id INTEGER REFERENCES patients(id),
            kind TEXT NOT NULL, item TEXT NOT NULL, value TEXT NOT NULL, time TEXT NOT NULL
        );
    """)


def require_patient(db, patient_id):
    if not db.execute("SELECT 1 FROM patients WHERE id=?", (patient_id,)).fetchone():
        raise HTTPException(404, "Patient not found")


class ProgressChange(BaseModel):
    status: Progress
    version: int = Field(ge=0)


class MedicationReviewChange(BaseModel):
    status: Literal["not_recorded", "review_requested", "reviewed_in_record"]
    version: int = Field(ge=0)


class ChecklistChange(BaseModel):
    day: str
    completed: bool
    version: int = Field(ge=0)


@router.get("/patients/{patient_id}", dependencies=[Depends(require_nurse)])
def overview(patient_id: int):
    day = day_utc()
    with closing(connect()) as db:
        initialize(db)
        require_patient(db, patient_id)
        row = db.execute("SELECT * FROM workspace_progress WHERE patient_id=?", (patient_id,)).fetchone()
        progress = dict(row) if row else {"status": "not_recorded", "version": 0, "updated": None}
        medication_row = db.execute("SELECT * FROM workspace_medication_review WHERE patient_id=?", (patient_id,)).fetchone()
        medication_review = dict(medication_row) if medication_row else {"status": "not_recorded", "version": 0, "updated": None}
        entries = {
            row["item"]: dict(row)
            for row in db.execute(
                "SELECT * FROM workspace_checklist WHERE patient_id=? AND day=?", (patient_id, day)
            )
        }
        checklist = [
            {"id": key, "label": label, "completed": bool(entries.get(key, {}).get("completed", False)),
             "version": entries.get(key, {}).get("version", 0), "updated": entries.get(key, {}).get("updated")}
            for key, label in CHECKLIST.items()
        ]
        events = [dict(row) for row in db.execute(
            "SELECT * FROM workspace_events WHERE patient_id=? ORDER BY id DESC LIMIT 12", (patient_id,)
        )]
        return {"day": day, "progress": progress, "medication_review": medication_review, "checklist": checklist, "events": events}


@router.post("/patients/{patient_id}/progress", dependencies=[Depends(require_nurse)])
def update_progress(patient_id: int, data: ProgressChange):
    with closing(connect()) as db:
        initialize(db)
        with db:
            db.execute("BEGIN IMMEDIATE")
            require_patient(db, patient_id)
            row = db.execute("SELECT status, version FROM workspace_progress WHERE patient_id=?", (patient_id,)).fetchone()
            version = row["version"] if row else 0
            status = row["status"] if row else "not_recorded"
            if version != data.version:
                raise HTTPException(409, "Progress changed. Reload the patient workspace.")
            if status != data.status:
                timestamp = now()
                db.execute(
                    "INSERT INTO workspace_progress(patient_id,status,version,updated) VALUES(?,?,?,?) "
                    "ON CONFLICT(patient_id) DO UPDATE SET status=excluded.status,version=excluded.version,updated=excluded.updated",
                    (patient_id, data.status, version + 1, timestamp),
                )
                db.execute(
                    "INSERT INTO workspace_events(patient_id,kind,item,value,time) VALUES(?,'progress','status',?,?)",
                    (patient_id, data.status, timestamp),
                )
    return overview(patient_id)


@router.post("/patients/{patient_id}/checklist/{item}", dependencies=[Depends(require_nurse)])
def update_checklist(patient_id: int, item: str, data: ChecklistChange):
    if item not in CHECKLIST:
        raise HTTPException(404, "Checklist item not found")
    if data.day != day_utc():
        raise HTTPException(409, "The checklist day changed. Reload the patient workspace.")
    with closing(connect()) as db:
        initialize(db)
        with db:
            db.execute("BEGIN IMMEDIATE")
            require_patient(db, patient_id)
            row = db.execute(
                "SELECT completed, version FROM workspace_checklist WHERE patient_id=? AND day=? AND item=?",
                (patient_id, data.day, item),
            ).fetchone()
            version = row["version"] if row else 0
            completed = bool(row["completed"]) if row else False
            if version != data.version:
                raise HTTPException(409, "Checklist changed. Reload the patient workspace.")
            if completed != data.completed:
                timestamp = now()
                db.execute(
                    "INSERT INTO workspace_checklist(patient_id,day,item,completed,version,updated) VALUES(?,?,?,?,?,?) "
                    "ON CONFLICT(patient_id,day,item) DO UPDATE SET completed=excluded.completed,"
                    "version=excluded.version,updated=excluded.updated",
                    (patient_id, data.day, item, int(data.completed), version + 1, timestamp),
                )
                db.execute(
                    "INSERT INTO workspace_events(patient_id,kind,item,value,time) VALUES(?,'checklist',?,?,?)",
                    (patient_id, item, "completed" if data.completed else "reopened", timestamp),
                )
    return overview(patient_id)


@router.post("/patients/{patient_id}/medication-review", dependencies=[Depends(require_nurse)])
def update_medication_review(patient_id: int, data: MedicationReviewChange):
    with closing(connect()) as db:
        initialize(db)
        with db:
            db.execute("BEGIN IMMEDIATE")
            require_patient(db, patient_id)
            row = db.execute("SELECT status, version FROM workspace_medication_review WHERE patient_id=?", (patient_id,)).fetchone()
            version = row["version"] if row else 0
            status = row["status"] if row else "not_recorded"
            if version != data.version:
                raise HTTPException(409, "Medication review changed. Reload the patient workspace.")
            if status != data.status:
                timestamp = now()
                db.execute(
                    "INSERT INTO workspace_medication_review(patient_id,status,version,updated) VALUES(?,?,?,?) "
                    "ON CONFLICT(patient_id) DO UPDATE SET status=excluded.status,version=excluded.version,updated=excluded.updated",
                    (patient_id, data.status, version + 1, timestamp),
                )
                db.execute(
                    "INSERT INTO workspace_events(patient_id,kind,item,value,time) VALUES(?,'medication_review','status',?,?)",
                    (patient_id, data.status, timestamp),
                )
    return overview(patient_id)
