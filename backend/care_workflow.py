"""Local communication development workflow. Uses synthetic patients."""
from contextlib import closing
from datetime import datetime, timezone
from pathlib import Path
from uuid import UUID
import sqlite3
from typing import Literal
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from auth import require_nurse

router = APIRouter(prefix="/care")
DB = Path(__file__).with_name("care_workflow.db")
LEGACY_DB = Path(__file__).with_name("caretrace.db")
Need = Literal["water", "help", "discomfort", "reposition", "toilet", "hunger"]
PATIENTS = [(1,"Arun Kumar","204"), (2,"Priya Sharma","205"), (3,"Ramesh Raj","206"),
            (4,"Lakshmi Devi","207"), (5,"Suresh Raj","208")]

def connect():
    db = sqlite3.connect(DB, timeout=10)
    db.row_factory = sqlite3.Row
    db.execute("PRAGMA foreign_keys=ON")
    db.executescript("""
    CREATE TABLE IF NOT EXISTS patients (
        id INTEGER PRIMARY KEY, name TEXT, room TEXT,
        age INTEGER, gender TEXT, care_notes TEXT, source TEXT, source_patient_id INTEGER
    );
    CREATE TABLE IF NOT EXISTS requests (
        id INTEGER PRIMARY KEY, submission TEXT UNIQUE, patient_id INTEGER REFERENCES patients(id),
        need TEXT, source TEXT, status TEXT, created TEXT, updated TEXT, version INTEGER);
    CREATE TABLE IF NOT EXISTS events (
        id INTEGER PRIMARY KEY, request_id INTEGER REFERENCES requests(id), status TEXT, time TEXT);
    """)
    columns = {row["name"] for row in db.execute("PRAGMA table_info(patients)")}
    additions = {
        "age": "INTEGER",
        "gender": "TEXT",
        "care_notes": "TEXT",
        "source": "TEXT",
        "source_patient_id": "INTEGER",
    }
    for name, kind in additions.items():
        if name not in columns:
            db.execute(f"ALTER TABLE patients ADD COLUMN {name} {kind}")
    db.execute("""CREATE UNIQUE INDEX IF NOT EXISTS idx_patient_legacy_source
                  ON patients(source, source_patient_id)""")
    db.executemany(
        "INSERT OR IGNORE INTO patients(id,name,room,source) VALUES(?,?,?,'demo')", PATIENTS
    )
    db.execute("UPDATE patients SET source='demo' WHERE source IS NULL AND source_patient_id IS NULL")

    # Keep the original CARETRACE patient records available in this workflow.
    # The older table has no room field, so imported room values stay clearly unassigned.
    if LEGACY_DB.exists():
        legacy = sqlite3.connect(LEGACY_DB, timeout=10)
        legacy.row_factory = sqlite3.Row
        try:
            legacy_tables = {row[0] for row in legacy.execute(
                "SELECT name FROM sqlite_master WHERE type='table'"
            )}
            if "patients" in legacy_tables:
                legacy_columns = {row["name"] for row in legacy.execute("PRAGMA table_info(patients)")}
                fields = ["id", "name"] + [
                    field if field in legacy_columns else f"NULL AS {field}"
                    for field in ("age", "gender", "care_notes")
                ]
                for patient in legacy.execute(
                    "SELECT " + ", ".join(fields) + " FROM patients ORDER BY id"
                ):
                    db.execute("""
                        INSERT INTO patients(name,room,age,gender,care_notes,source,source_patient_id)
                        VALUES(?, 'Not assigned', ?, ?, ?, 'caretrace', ?)
                        ON CONFLICT(source, source_patient_id) DO UPDATE SET
                            name=excluded.name, age=excluded.age, gender=excluded.gender,
                            care_notes=excluded.care_notes
                    """, (patient["name"], patient["age"], patient["gender"],
                          patient["care_notes"], patient["id"]))
        finally:
            legacy.close()
    db.commit()
    return db

def now():
    return datetime.now(timezone.utc).isoformat()

def lookup(db, id):
    row = db.execute("SELECT r.*, p.name, p.room FROM requests r JOIN patients p ON p.id=r.patient_id WHERE r.id=?", (id,)).fetchone()
    if not row:
        raise HTTPException(404, "Request not found")
    return dict(row)

class Submission(BaseModel):
    submission: UUID
    patient_id: int
    need: Need
    source: Literal["gaze", "manual"]
    confirmed: Literal[True]

class Change(BaseModel):
    status: Literal["acknowledged", "resolved"]
    version: int

@router.get("/patients")
def patients():
    with closing(connect()) as db:
        return [dict(r) for r in db.execute("SELECT * FROM patients")]

@router.post("/requests", status_code=201)
def create(data: Submission):
    with closing(connect()) as db, db:
        db.execute("BEGIN IMMEDIATE")
        old = db.execute("SELECT * FROM requests WHERE submission=?", (str(data.submission),)).fetchone()
        if old:
            if (old["patient_id"], old["need"], old["source"]) != (data.patient_id, data.need, data.source):
                raise HTTPException(409, "Submission already used")
            return lookup(db, old["id"])
        if not db.execute("SELECT 1 FROM patients WHERE id=?", (data.patient_id,)).fetchone():
            raise HTTPException(404, "Patient not found")
        t = now()
        cur = db.execute("INSERT INTO requests(submission,patient_id,need,source,status,created,updated,version) VALUES(?,?,?,?,'pending',?,?,1)",
            (str(data.submission),data.patient_id,data.need,data.source,t,t))
        db.execute("INSERT INTO events(request_id,status,time) VALUES(?,'pending',?)", (cur.lastrowid,t))
        return lookup(db, cur.lastrowid)

@router.get("/requests", dependencies=[Depends(require_nurse)])
def requests():
    with closing(connect()) as db:
        return [lookup(db, r[0]) for r in db.execute("SELECT id FROM requests ORDER BY id DESC")]

@router.post("/requests/{id}/transition", dependencies=[Depends(require_nurse)])
def transition(id: int, data: Change):
    with closing(connect()) as db, db:
        db.execute("BEGIN IMMEDIATE")
        row = lookup(db,id)
        allowed = {"pending":"acknowledged", "acknowledged":"resolved"}
        if row["version"] != data.version or allowed.get(row["status"]) != data.status:
            raise HTTPException(409, "Refresh the request and try again")
        t = now()
        db.execute("UPDATE requests SET status=?, updated=?, version=version+1 WHERE id=?", (data.status,t,id))
        db.execute("INSERT INTO events(request_id,status,time) VALUES(?,?,?)", (id,data.status,t))
        return lookup(db,id)

@router.get("/requests/{id}/history", dependencies=[Depends(require_nurse)])
def history(id: int):
    with closing(connect()) as db:
        lookup(db,id)
        return [dict(r) for r in db.execute("SELECT * FROM events WHERE request_id=? ORDER BY id", (id,))]
