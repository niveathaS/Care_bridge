"""Nurse coordination and operational reporting for the local workspace."""
from contextlib import closing
from datetime import datetime, timedelta, timezone
from typing import Literal
import logging

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from care_workflow import connect, now
from auth import require_nurse

router = APIRouter(prefix="/care/nurse-operations")
logger = logging.getLogger(__name__)
MONITOR_TABLES = {"face": "face_monitor_alerts", "body": "body_monitor_alerts", "noise": "noise_alerts"}


def initialize(db):
    db.executescript("""
        CREATE TABLE IF NOT EXISTS nurse_assignments (
            patient_id INTEGER PRIMARY KEY REFERENCES patients(id), nurse TEXT NOT NULL, updated TEXT NOT NULL
        );
        CREATE TABLE IF NOT EXISTS nurse_handover (
            id INTEGER PRIMARY KEY, author TEXT NOT NULL, note TEXT NOT NULL, created TEXT NOT NULL
        );
        CREATE TABLE IF NOT EXISTS nurse_alert_reviews (
            kind TEXT NOT NULL, alert_id TEXT NOT NULL, outcome TEXT NOT NULL,
            reviewer TEXT NOT NULL, created TEXT NOT NULL, PRIMARY KEY(kind, alert_id)
        );
        CREATE TABLE IF NOT EXISTS nurse_assignment_events (
            id INTEGER PRIMARY KEY, patient_id INTEGER NOT NULL, nurse TEXT NOT NULL, created TEXT NOT NULL
        );
    """)
    columns = {row["name"] for row in db.execute("PRAGMA table_info(nurse_handover)")}
    for name, kind in (("patient_id", "INTEGER REFERENCES patients(id)"), ("shift_start", "TEXT")):
        if name not in columns:
            db.execute(f"ALTER TABLE nurse_handover ADD COLUMN {name} {kind}")
    db.commit()


def table_exists(db, table):
    return bool(db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name=?", (table,)).fetchone())


def require_patient(db, patient_id):
    if not db.execute("SELECT 1 FROM patients WHERE id=?", (patient_id,)).fetchone():
        raise HTTPException(404, "Patient not found")


def shift_start(current):
    current = current.astimezone(timezone.utc)
    return current.replace(hour=(current.hour // 8) * 8, minute=0, second=0, microsecond=0)


class Assignment(BaseModel):
    nurse: str = Field(max_length=100)
    expected_updated: str | None = None


class Handover(BaseModel):
    author: str = Field(min_length=1, max_length=100)
    note: str = Field(min_length=1, max_length=2000)
    patient_id: int | None = Field(default=None, gt=0)


class Review(BaseModel):
    kind: Literal["face", "body", "noise"]
    alert_id: str = Field(min_length=1, max_length=100)
    outcome: Literal["false_alert", "confirmed", "uncertain"]
    reviewer: str = Field(min_length=1, max_length=100)
    expected_updated: str | None = None


def elapsed(a, b):
    if not a or not b:
        return None
    try:
        seconds = (datetime.fromisoformat(b) - datetime.fromisoformat(a)).total_seconds()
        return seconds if seconds >= 0 else None
    except (ValueError, TypeError):
        return None


def activity(db, patient_id=None, limit=100):
    entries = []
    args = (patient_id, patient_id)
    entries.extend(dict(r) for r in db.execute("""
        SELECT e.time, r.patient_id, p.name AS patient_name, 'Requests' AS source,
               'Request ' || r.id || ' - ' || e.status AS description
        FROM events e JOIN requests r ON r.id=e.request_id
        LEFT JOIN patients p ON p.id=r.patient_id WHERE (? IS NULL OR r.patient_id=?)
        ORDER BY e.time DESC LIMIT ?""", (*args, limit)))
    entries.extend(dict(r) for r in db.execute("""
        SELECT a.created AS time, a.patient_id, p.name AS patient_name, 'Assignments' AS source,
               'Nurse assignment - ' || COALESCE(NULLIF(a.nurse, ''), 'Unassigned') AS description
        FROM nurse_assignment_events a LEFT JOIN patients p ON p.id=a.patient_id
        WHERE (? IS NULL OR a.patient_id=?) ORDER BY a.created DESC LIMIT ?""", (*args, limit)))
    entries.extend(dict(r) for r in db.execute("""
        SELECT h.created AS time, h.patient_id, p.name AS patient_name, 'Shift handover' AS source,
               'Handover note saved by ' || h.author AS description
        FROM nurse_handover h LEFT JOIN patients p ON p.id=h.patient_id
        WHERE h.patient_id IS NOT NULL AND (? IS NULL OR h.patient_id=?)
        ORDER BY h.created DESC LIMIT ?""", (*args, limit)))
    if table_exists(db, "workspace_events"):
        entries.extend(dict(r) for r in db.execute("""
            SELECT e.time, e.patient_id, p.name AS patient_name, 'Care workspace' AS source,
                   e.kind || ' - ' || e.item || ' - ' || e.value AS description
            FROM workspace_events e LEFT JOIN patients p ON p.id=e.patient_id
            WHERE (? IS NULL OR e.patient_id=?) ORDER BY e.time DESC LIMIT ?""", (*args, limit)))
    for kind, table in MONITOR_TABLES.items():
        if not table_exists(db, table):
            continue
        entries.extend(dict(r) for r in db.execute(f"""
            SELECT a.created AS time, a.patient_id, p.name AS patient_name,
                   ? AS source, ? AS description
            FROM {table} a LEFT JOIN patients p ON p.id=a.patient_id
            WHERE (? IS NULL OR a.patient_id=?) ORDER BY a.created DESC LIMIT ?""",
            (kind + " monitor", kind + " observation recorded", *args, limit)))
        if table_exists(db, "nurse_alert_reviews"):
            entries.extend(dict(r) for r in db.execute(f"""
                SELECT v.created AS time, a.patient_id, p.name AS patient_name,
                       'Quality review' AS source,
                       'Observation marked ' || v.outcome || ' by ' || v.reviewer AS description
                FROM nurse_alert_reviews v JOIN {table} a ON CAST(a.id AS TEXT)=v.alert_id
                LEFT JOIN patients p ON p.id=a.patient_id
                WHERE v.kind=? AND (? IS NULL OR a.patient_id=?)
                ORDER BY v.created DESC LIMIT ?""", (kind, *args, limit)))
    return sorted(entries, key=lambda r: r["time"] or "", reverse=True)[:limit]


@router.get("/overview", dependencies=[Depends(require_nurse)])
def overview():
    start = shift_start(datetime.now(timezone.utc))
    with closing(connect()) as db:
        initialize(db)
        shifts = []
        for i in range(5, -1, -1):
            begin = start - timedelta(hours=8*i)
            end = begin + timedelta(hours=8)
            count = db.execute("SELECT COUNT(*) FROM requests WHERE created>=? AND created<?",
                               (begin.isoformat(), end.isoformat())).fetchone()[0]
            shifts.append({"start": begin.isoformat(), "end": end.isoformat(), "count": count})
        rows = db.execute("""SELECT r.id,r.created,
            MIN(CASE WHEN e.status='acknowledged' THEN e.time END) AS ack,
            MIN(CASE WHEN e.status='resolved' THEN e.time END) AS resolved
            FROM requests r LEFT JOIN events e ON e.request_id=r.id GROUP BY r.id""").fetchall()
        ack = [v for r in rows if (v := elapsed(r["created"], r["ack"])) is not None]
        resolution = [v for r in rows if (v := elapsed(r["created"], r["resolved"])) is not None]
        assignments = [dict(r) for r in db.execute("SELECT * FROM nurse_assignments")]
        notes = [dict(r) for r in db.execute("""SELECT h.*, p.name AS patient_name FROM nurse_handover h
            LEFT JOIN patients p ON p.id=h.patient_id ORDER BY h.id DESC LIMIT 30""")]
        counts = dict(db.execute("""SELECT COUNT(CASE WHEN status!='resolved' THEN 1 END) AS outstanding,
            COUNT(CASE WHEN status='pending' AND need='help' THEN 1 END) AS pending_emergencies,
            COUNT(CASE WHEN status='acknowledged' THEN 1 END) AS awaiting_resolution,
            COUNT(CASE WHEN status='resolved' THEN 1 END) AS resolved_requests,
            COUNT(CASE WHEN need='help' THEN 1 END) AS emergency_requests,
            COUNT(CASE WHEN status='pending' THEN 1 END) AS pending_requests FROM requests""").fetchone())
        reviews = db.execute("SELECT COUNT(*) FROM nurse_alert_reviews WHERE outcome='false_alert'").fetchone()[0]
        candidates = []
        for kind, table in MONITOR_TABLES.items():
            if not table_exists(db, table):
                continue
            candidates.extend(dict(row) for row in db.execute(f"""
                SELECT a.id, a.created, p.name, p.room, ? AS kind, v.outcome, v.reviewer,
                       v.created AS review_updated
                FROM {table} a LEFT JOIN patients p ON p.id=a.patient_id
                LEFT JOIN nurse_alert_reviews v ON v.kind=? AND v.alert_id=a.id
                ORDER BY a.created DESC LIMIT 50""", (kind, kind)))
        candidates.sort(key=lambda row: row["created"], reverse=True)
        return {**counts, "shifts": shifts, "shift_timezone": "UTC", "current_shift": shifts[-1],
                "average_ack_seconds": sum(ack)/len(ack) if ack else None,
                "average_resolution_seconds": sum(resolution)/len(resolution) if resolution else None,
                "ack_samples": len(ack), "resolution_samples": len(resolution), "false_alerts": reviews,
                "assignments": assignments, "handovers": notes, "review_candidates": candidates[:100],
                "recent_activity": activity(db, limit=20)}


@router.post("/assignments/{patient_id}", dependencies=[Depends(require_nurse)])
def assign(patient_id: int, data: Assignment):
    with closing(connect()) as db:
        initialize(db)
        with db:
            db.execute("BEGIN IMMEDIATE")
            require_patient(db, patient_id)
            row = db.execute("SELECT updated FROM nurse_assignments WHERE patient_id=?", (patient_id,)).fetchone()
            if data.expected_updated is not None and data.expected_updated != (row["updated"] if row else ""):
                raise HTTPException(409, "Assignment changed. Review the current assignment.")
            stamp = now()
            db.execute("""INSERT INTO nurse_assignments(patient_id,nurse,updated) VALUES(?,?,?)
                ON CONFLICT(patient_id) DO UPDATE SET nurse=excluded.nurse,updated=excluded.updated""",
                (patient_id, data.nurse.strip(), stamp))
            db.execute("INSERT INTO nurse_assignment_events(patient_id,nurse,created) VALUES(?,?,?)",
                       (patient_id, data.nurse.strip(), stamp))
    return {"saved": True}


@router.post("/handovers", dependencies=[Depends(require_nurse)])
def handover(data: Handover):
    if not data.author.strip() or not data.note.strip():
        raise HTTPException(422, "Author and note are required")
    with closing(connect()) as db:
        initialize(db)
        with db:
            if data.patient_id is not None:
                require_patient(db, data.patient_id)
            stamp = now()
            db.execute("""INSERT INTO nurse_handover(author,note,created,patient_id,shift_start)
                VALUES(?,?,?,?,?)""", (data.author.strip(), data.note.strip(), stamp,
                data.patient_id, shift_start(datetime.now(timezone.utc)).isoformat()))
    return {"saved": True}


@router.post("/reviews", dependencies=[Depends(require_nurse)])
def review(data: Review):
    if not data.reviewer.strip():
        raise HTTPException(422, "Reviewer is required")
    with closing(connect()) as db:
        initialize(db)
        with db:
            db.execute("BEGIN IMMEDIATE")
            table = MONITOR_TABLES[data.kind]
            if not table_exists(db, table) or not db.execute(
                f"SELECT 1 FROM {table} WHERE id=?", (data.alert_id,)
            ).fetchone():
                raise HTTPException(404, "Monitor alert not found")
            row = db.execute("SELECT created FROM nurse_alert_reviews WHERE kind=? AND alert_id=?",
                             (data.kind, data.alert_id)).fetchone()
            if data.expected_updated is not None and data.expected_updated != (row["created"] if row else ""):
                raise HTTPException(409, "Review changed. Review the current outcome.")
            db.execute("""INSERT INTO nurse_alert_reviews VALUES(?,?,?,?,?)
                ON CONFLICT(kind,alert_id) DO UPDATE SET outcome=excluded.outcome,reviewer=excluded.reviewer,created=excluded.created""",
                (data.kind, data.alert_id, data.outcome, data.reviewer.strip(), now()))
    return {"saved": True}


@router.get("/patients/{patient_id}/timeline", dependencies=[Depends(require_nurse)])
def timeline(patient_id: int):
    with closing(connect()) as db:
        initialize(db)
        require_patient(db, patient_id)
        return activity(db, patient_id)


def daily_report():
    start = datetime.now(timezone.utc).replace(hour=0, minute=0, second=0, microsecond=0)
    end = start + timedelta(days=1)
    bounds = (start.isoformat(), end.isoformat())
    with closing(connect()) as db:
        initialize(db)
        received = db.execute("SELECT COUNT(*) FROM requests WHERE created>=? AND created<?", bounds).fetchone()[0]
        emergencies = db.execute("SELECT COUNT(*) FROM requests WHERE need='help' AND created>=? AND created<?", bounds).fetchone()[0]
        resolved = db.execute("SELECT COUNT(DISTINCT request_id) FROM events WHERE status='resolved' AND time>=? AND time<?", bounds).fetchone()[0]
        outstanding = db.execute("SELECT COUNT(*) FROM requests WHERE status!='resolved'").fetchone()[0]
        # A false alert is counted by its original receipt time once reviewed as false.
        false_alerts = 0
        for kind, table in MONITOR_TABLES.items():
            if table_exists(db, table):
                false_alerts += db.execute(f"""SELECT COUNT(*) FROM {table} a
                    JOIN nurse_alert_reviews v ON v.kind=? AND v.alert_id=CAST(a.id AS TEXT)
                    WHERE v.outcome='false_alert' AND a.created>=? AND a.created<?""", (kind, *bounds)).fetchone()[0]
        rows = db.execute("""SELECT r.created,e.status,e.time FROM events e JOIN requests r ON r.id=e.request_id
            WHERE e.status IN ('acknowledged','resolved') AND e.time>=? AND e.time<?""", bounds).fetchall()
        times = {status: [v for row in rows if row['status'] == status and (v := elapsed(row['created'], row['time'])) is not None]
                 for status in ('acknowledged', 'resolved')}
        return {"start": bounds[0], "end": bounds[1], "timezone": "UTC", "received": received,
                "emergencies": emergencies, "resolved": resolved, "outstanding": outstanding, "false_alerts": false_alerts,
                "ack_samples": len(times['acknowledged']), "resolution_samples": len(times['resolved']),
                "average_ack_seconds": sum(times['acknowledged']) / len(times['acknowledged']) if times['acknowledged'] else None,
                "average_resolution_seconds": sum(times['resolved']) / len(times['resolved']) if times['resolved'] else None}


@router.get("/dashboard", dependencies=[Depends(require_nurse)])
def dashboard():
    import care_workflow
    import face_monitor_api
    import body_monitor_api
    import noise_alerts
    import live_media

    errors = {}
    def read(name, function, fallback=None):
        try:
            return function()
        except Exception:
            logger.exception("Nurse dashboard source unavailable: %s", name)
            errors[name] = True
            return fallback

    queue = {
        "requests": read("requests", care_workflow.requests, []),
        "face": read("face", lambda: face_monitor_api.list_nurse_alerts(queue=True), []),
        "body": read("body", lambda: body_monitor_api.alerts(queue=True), []),
        "noise": read("noise", lambda: noise_alerts.list_noise_alerts(queue=True), []),
    }
    operations = read("operations", overview)
    patients = read("patients", care_workflow.patients, [])
    def monitor_summary(get_status):
        status = get_status()
        return {key: status[key] for key in ("running", "configured", "has_frame", "patient", "patient_id", "status")
                if key in status}
    face = read("face_status", lambda: monitor_summary(face_monitor_api.status))
    body = read("body_status", lambda: monitor_summary(body_monitor_api.status))
    sessions = read("sessions", lambda: [
        {"patient_id": patient["id"], **live_media.session_status(patient["id"])}
        for patient in patients
    ], [])
    overview_metrics = None
    if operations is not None and not errors and patients is not None:
        open_requests = [r for r in queue["requests"] if r["status"] != "resolved"]
        active_ids = {r["patient_id"] for r in open_requests if r.get("patient_id")}
        for kind in ("face", "body", "noise"):
            active_ids.update(r["patient_id"] for r in queue[kind] if r.get("patient_id"))
        active_ids.update(s["patient_id"] for s in sessions if s.get("active"))
        active_ids.update(m["patient_id"] for m in (face, body) if m and m.get("running") and m.get("patient_id"))
        monitor_count = sum(bool(s.get("active")) for s in sessions)
        monitor_count += int(bool(face and face.get("running"))) + int(bool(body and body.get("running")))
        overview_metrics = {
            "active_patients": len(active_ids), "directory_patients": len(patients),
            "active_monitor_sessions": monitor_count,
            "open_by_source": {"requests": len(open_requests), **{k: len(queue[k]) for k in ("face", "body", "noise")}},
        }
    daily = read("daily_report", daily_report)
    return {"daily_report": daily, "queue": queue, "operations": operations, "patients": patients,
            "monitors": {"face": face, "body": body, "sessions": sessions},
            "overview": overview_metrics, "errors": errors, "updated": now()}
