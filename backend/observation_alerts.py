"""Simulated observation review queue. Not a clinical monitoring system."""
from contextlib import closing
from typing import Literal
from uuid import UUID

from fastapi import APIRouter, HTTPException, Query
from pydantic import BaseModel, Field, model_validator

from care_workflow import connect, now

router = APIRouter(prefix="/care", tags=["Simulated observations"])

Kind = Literal["facial_grimace", "vocalization", "hand_movement", "body_movement",
               "camera_unavailable", "microphone_unavailable"]
Quality = Literal["usable", "uncertain", "unavailable"]
Status = Literal["pending", "acknowledged", "resolved"]

# These are descriptions of observations, never diagnoses or confirmed needs.
REASONS = {
    "facial_grimace": "A simulated facial grimace was recorded. Check the patient if appropriate.",
    "vocalization": "A simulated vocalization was recorded. Its meaning is unknown.",
    "hand_movement": "A simulated hand movement was recorded. Its meaning is unknown.",
    "body_movement": "A simulated body movement was recorded. Its meaning is unknown.",
    "camera_unavailable": "The simulated camera signal is unavailable. Check monitoring availability.",
    "microphone_unavailable": "The simulated microphone signal is unavailable. Check monitoring availability.",
}
UNAVAILABLE = {"camera_unavailable", "microphone_unavailable"}


class Observation(BaseModel):
    event_id: UUID
    patient_id: int = Field(gt=0)
    mode: Literal["simulation"]
    kind: Kind
    quality: Quality

    @model_validator(mode="after")
    def check_quality(self):
        if (self.kind in UNAVAILABLE) != (self.quality == "unavailable"):
            raise ValueError("Unavailable signals must use an unavailable kind and quality.")
        return self


class AlertChange(BaseModel):
    status: Literal["acknowledged", "resolved"]
    version: int = Field(ge=1)


def initialize(db):
    db.executescript("""
        CREATE TABLE IF NOT EXISTS simulated_alerts (
            id INTEGER PRIMARY KEY, patient_id INTEGER NOT NULL REFERENCES patients(id),
            kind TEXT NOT NULL, status TEXT NOT NULL, version INTEGER NOT NULL,
            created TEXT NOT NULL, last_seen TEXT NOT NULL
        );
        CREATE UNIQUE INDEX IF NOT EXISTS simulated_alert_active
            ON simulated_alerts(patient_id, kind) WHERE status != 'resolved';
        CREATE TABLE IF NOT EXISTS simulated_observations (
            id INTEGER PRIMARY KEY, event_id TEXT NOT NULL UNIQUE,
            patient_id INTEGER NOT NULL REFERENCES patients(id), kind TEXT NOT NULL,
            quality TEXT NOT NULL, recorded TEXT NOT NULL,
            alert_id INTEGER REFERENCES simulated_alerts(id)
        );
        CREATE TABLE IF NOT EXISTS simulated_alert_history (
            id INTEGER PRIMARY KEY, alert_id INTEGER NOT NULL REFERENCES simulated_alerts(id),
            action TEXT NOT NULL, time TEXT NOT NULL
        );
    """)


def require_patient(db, patient_id):
    if not db.execute("SELECT 1 FROM patients WHERE id=?", (patient_id,)).fetchone():
        raise HTTPException(404, "Patient not found")


def alert_details(db, alert_id):
    row = db.execute("SELECT * FROM simulated_alerts WHERE id=?", (alert_id,)).fetchone()
    if not row:
        raise HTTPException(404, "Alert not found")
    result = dict(row)
    result["mode"] = "simulation"
    result["reason"] = REASONS[row["kind"]]
    result["category"] = "monitoring_issue" if row["kind"] in UNAVAILABLE else "observation_review"
    result["patient_confirmed"] = False
    result["observation_count"] = db.execute(
        "SELECT COUNT(*) FROM simulated_observations WHERE alert_id=?", (alert_id,)
    ).fetchone()[0]
    result["recent_observations"] = [dict(r) for r in db.execute(
        "SELECT event_id,kind,quality,recorded FROM simulated_observations WHERE alert_id=? ORDER BY id DESC LIMIT 20",
        (alert_id,),
    )]
    result["history"] = [dict(r) for r in db.execute(
        "SELECT action,time FROM simulated_alert_history WHERE alert_id=? ORDER BY id", (alert_id,)
    )]
    return result


@router.post("/observations", status_code=201)
def record_observation(data: Observation):
    with closing(connect()) as db:
        initialize(db)
        with db:
            db.execute("BEGIN IMMEDIATE")
            require_patient(db, data.patient_id)
            old = db.execute("SELECT * FROM simulated_observations WHERE event_id=?", (str(data.event_id),)).fetchone()
            if old:
                if (old["patient_id"], old["kind"], old["quality"]) != (data.patient_id, data.kind, data.quality):
                    raise HTTPException(409, "Event ID already used for a different observation")
                return {"observation_id": old["id"], "alert_id": old["alert_id"], "mode": "simulation"}
            timestamp = now()
            alert_id = None
            # Uncertain observations are retained for evaluation without notifying.
            if data.quality != "uncertain":
                active = db.execute(
                    "SELECT * FROM simulated_alerts WHERE patient_id=? AND kind=? AND status != 'resolved'",
                    (data.patient_id, data.kind),
                ).fetchone()
                if active:
                    alert_id = active["id"]
                    db.execute("UPDATE simulated_alerts SET last_seen=?,version=version+1,status='pending' WHERE id=?",
                               (timestamp, alert_id))
                    if active["status"] == "acknowledged":
                        db.execute("INSERT INTO simulated_alert_history(alert_id,action,time) VALUES(?,'reopened',?)",
                                   (alert_id, timestamp))
                else:
                    cursor = db.execute(
                        "INSERT INTO simulated_alerts(patient_id,kind,status,version,created,last_seen) VALUES(?,?,'pending',1,?,?)",
                        (data.patient_id, data.kind, timestamp, timestamp),
                    )
                    alert_id = cursor.lastrowid
                    db.execute("INSERT INTO simulated_alert_history(alert_id,action,time) VALUES(?,'created',?)",
                               (alert_id, timestamp))
            cursor = db.execute(
                "INSERT INTO simulated_observations(event_id,patient_id,kind,quality,recorded,alert_id) VALUES(?,?,?,?,?,?)",
                (str(data.event_id), data.patient_id, data.kind, data.quality, timestamp, alert_id),
            )
            return {"observation_id": cursor.lastrowid, "alert_id": alert_id, "mode": "simulation"}


@router.get("/observation-alerts")
def list_alerts(patient_id: int | None = Query(default=None, gt=0), status: Status | None = None):
    with closing(connect()) as db:
        initialize(db)
        rows = db.execute(
            "SELECT id FROM simulated_alerts WHERE (? IS NULL OR patient_id=?) AND (? IS NULL OR status=?) "
            "ORDER BY last_seen DESC,id DESC LIMIT 100", (patient_id, patient_id, status, status)
        ).fetchall()
        return [alert_details(db, row["id"]) for row in rows]


@router.get("/observation-alerts/{alert_id}")
def get_alert(alert_id: int):
    with closing(connect()) as db:
        initialize(db)
        return alert_details(db, alert_id)


@router.post("/observation-alerts/{alert_id}/transition")
def change_alert(alert_id: int, data: AlertChange):
    with closing(connect()) as db:
        initialize(db)
        with db:
            db.execute("BEGIN IMMEDIATE")
            row = db.execute("SELECT * FROM simulated_alerts WHERE id=?", (alert_id,)).fetchone()
            if not row:
                raise HTTPException(404, "Alert not found")
            allowed = {"pending": "acknowledged", "acknowledged": "resolved"}
            if row["version"] != data.version or allowed.get(row["status"]) != data.status:
                raise HTTPException(409, "Alert changed. Refresh and try again.")
            db.execute("UPDATE simulated_alerts SET status=?,version=version+1 WHERE id=?", (data.status, alert_id))
            db.execute("INSERT INTO simulated_alert_history(alert_id,action,time) VALUES(?,?,?)",
                       (alert_id, data.status, now()))
        return alert_details(db, alert_id)
