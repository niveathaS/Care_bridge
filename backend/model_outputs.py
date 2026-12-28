"""Persist standardized monitor observations from the CareBridge backend.

Only numeric/derived observations are stored here. Camera frames and audio
content are deliberately not written to the database.
"""
import json
import sqlite3
from contextlib import closing
from datetime import datetime, timezone
from pathlib import Path
from typing import Literal
from uuid import uuid4

from fastapi import APIRouter, Query

from care_workflow import connect

router = APIRouter(prefix="/care/model-outputs", tags=["Model observations"])
DB = Path(__file__).with_name("care_workflow.db")
MODEL_OUTPUT_SCHEMA_VERSION = 1

# These keys mirror the model-specific fields in the supplied database design.
# Unsupported measurements remain null instead of being estimated or fabricated.
MODEL_FEATURE_FIELDS = {
    "facial_behaviour": (
        "face_detected", "face_confidence", "eye_aspect_ratio", "mouth_aspect_ratio",
        "eyebrow_distance", "facial_movement_score", "expression_features", "face_orientation",
    ),
    "eye_behaviour": (
        "eye_detected", "left_eye_openness", "right_eye_openness", "gaze_direction",
        "gaze_x", "gaze_y", "gaze_movement_frequency", "tracking_confidence",
    ),
    "voice_audio": (
        "audio_available", "voice_activity_detected", "vocalisation_frequency",
        "sound_intensity", "pitch_mean", "pitch_variation", "vocalisation_duration",
        "audio_quality",
    ),
    "body_movement_breathing": (
        "body_detected", "pose_confidence", "movement_score", "movement_frequency",
        "movement_direction", "keypoint_visibility", "breathing_movement_score",
        "estimated_breathing_rate",
    ),
}


def utc_now():
    return datetime.now(timezone.utc).isoformat(timespec="milliseconds")


def _db():
    db = sqlite3.connect(DB, timeout=10)
    db.row_factory = sqlite3.Row
    db.execute("PRAGMA foreign_keys=ON")
    return db


def _bootstrap_patient_schema():
    # Reuse the established patient migration/seeding logic at session/query boundaries.
    # Per-observation writes use _db() directly to avoid repeating those migrations at 1 Hz.
    with closing(connect()):
        pass


def ensure_schema(db):
    db.execute("""CREATE TABLE IF NOT EXISTS model_monitor_sessions (
        id TEXT PRIMARY KEY,
        patient_id INTEGER REFERENCES patients(id),
        patient_code TEXT,
        model_name TEXT NOT NULL,
        source_session_id TEXT,
        started_at TEXT NOT NULL,
        ended_at TEXT,
        status TEXT NOT NULL DEFAULT 'running',
        summary TEXT,
        metadata TEXT NOT NULL DEFAULT '{}'
    )""")
    db.execute("""CREATE TABLE IF NOT EXISTS model_observations (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        session_id TEXT NOT NULL REFERENCES model_monitor_sessions(id),
        patient_id INTEGER REFERENCES patients(id),
        patient_code TEXT,
        timestamp TEXT NOT NULL,
        model_name TEXT NOT NULL,
        features TEXT NOT NULL,
        confidence REAL,
        data_quality TEXT NOT NULL,
        status TEXT NOT NULL,
        duration REAL,
        created_at TEXT NOT NULL
    )""")
    db.execute("CREATE INDEX IF NOT EXISTS idx_model_observations_patient_time "
               "ON model_observations(patient_id, timestamp)")
    db.execute("CREATE INDEX IF NOT EXISTS idx_model_observations_session_time "
               "ON model_observations(session_id, timestamp)")
    db.execute("CREATE INDEX IF NOT EXISTS idx_model_observations_name_time "
               "ON model_observations(model_name, timestamp)")


def normalize_features(model_name, features):
    """Always include the complete design field set for this model."""
    if model_name not in MODEL_FEATURE_FIELDS:
        raise ValueError(f"Unsupported model name: {model_name}")
    incoming = dict(features or {})
    result = {field: incoming.pop(field, None) for field in MODEL_FEATURE_FIELDS[model_name]}
    # Preserve useful additional report values such as face score and movement labels.
    result.update(incoming)
    return result


def start_session(model_name, patient_id=None, patient_code=None, source_session_id=None,
                  metadata=None):
    if model_name not in MODEL_FEATURE_FIELDS:
        raise ValueError(f"Unsupported model name: {model_name}")
    session_id = uuid4().hex
    started = utc_now()
    metadata = {"output_schema_version": MODEL_OUTPUT_SCHEMA_VERSION, **(metadata or {})}
    _bootstrap_patient_schema()
    with closing(_db()) as db, db:
        ensure_schema(db)
        db.execute("""INSERT INTO model_monitor_sessions
            (id,patient_id,patient_code,model_name,source_session_id,started_at,metadata)
            VALUES(?,?,?,?,?,?,?)""",
            (session_id, patient_id, patient_code, model_name,
             str(source_session_id) if source_session_id is not None else None,
             started, json.dumps(metadata, separators=(",", ":"))))
    return session_id


def record(session_id, model_name, features, *, patient_id=None, patient_code=None,
           confidence=None, data_quality="not assessed", status="successful", duration=None,
           timestamp=None):
    """Write one normalized observation; features holds the model-specific fields."""
    stamp = timestamp or utc_now()
    normalized_features = normalize_features(model_name, features)
    with closing(_db()) as db, db:
        row = db.execute("SELECT patient_id,patient_code,model_name FROM model_monitor_sessions WHERE id=?",
                         (session_id,)).fetchone()
        if row is None:
            raise ValueError("Model monitor session not found")
        if row["model_name"] != model_name:
            raise ValueError("Model name does not match monitor session")
        resolved_patient_id = patient_id if patient_id is not None else row["patient_id"]
        resolved_patient_code = patient_code if patient_code is not None else row["patient_code"]
        db.execute("""INSERT INTO model_observations
            (session_id,patient_id,patient_code,timestamp,model_name,features,confidence,
             data_quality,status,duration,created_at)
            VALUES(?,?,?,?,?,?,?,?,?,?,?)""",
            (session_id, resolved_patient_id, resolved_patient_code, stamp, model_name,
             json.dumps(normalized_features, separators=(",", ":"), allow_nan=False),
             confidence, data_quality, status, duration, utc_now()))


def end_session(session_id, status="completed", summary=None, metadata=None):
    with closing(_db()) as db, db:
        db.execute("""UPDATE model_monitor_sessions
            SET ended_at=?,status=?,summary=COALESCE(?,summary),metadata=? WHERE id=?""",
            (utc_now(), status, summary,
             json.dumps(metadata or {}, separators=(",", ":")), session_id))


def _decode_observation(row):
    item = dict(row)
    try:
        item["features"] = json.loads(item["features"])
    except (TypeError, json.JSONDecodeError):
        item["features"] = {}
    return item


HOSPITAL_FEATURES = {
    "facial_behaviour": (
        "face_detected", "face_score", "face_state", "expression_label",
        "pain_meter_percent", "movement_labels",
    ),
    "eye_behaviour": (
        "eye_detected", "gaze_direction", "gaze_x", "gaze_y", "tracking_confidence",
    ),
    "voice_audio": ("audio_available", "sound_type", "sound_intensity", "audio_quality"),
    "body_movement_breathing": (
        "body_detected", "movement_score", "movement_frequency", "movement_label",
        "breathing_status", "breathing_movement_score", "estimated_breathing_rate",
        "eyes_open", "eye_observation",
    ),
}


def _hospital_view(item):
    fields = HOSPITAL_FEATURES.get(item["model_name"], ())
    features = item.get("features") or {}
    item["features"] = {name: features.get(name) for name in fields}
    return item


@router.get("")
def list_outputs(patient_id: int | None = None, model_name: str | None = None,
                 session_id: str | None = None,
                 patient_code: str | None = Query(default=None, max_length=32),
                 view: Literal["summary", "full"] = "summary",
                 limit: int = Query(default=200, ge=1, le=1000)):
    _bootstrap_patient_schema()
    with closing(_db()) as db:
        ensure_schema(db)
        clauses, values = [], []
        for column, value in (("patient_id", patient_id), ("patient_code", patient_code),
                              ("model_name", model_name),
                              ("session_id", session_id)):
            if value is not None:
                clauses.append(f"{column}=?")
                values.append(value)
        where = " WHERE " + " AND ".join(clauses) if clauses else ""
        rows = db.execute("SELECT * FROM model_observations" + where +
                          " ORDER BY timestamp DESC,id DESC LIMIT ?", (*values, limit)).fetchall()
        result = [_decode_observation(row) for row in rows]
        return result if view == "full" else [_hospital_view(item) for item in result]


@router.get("/sessions")
def list_sessions(patient_id: int | None = None, model_name: str | None = None,
                  patient_code: str | None = Query(default=None, max_length=32),
                  limit: int = Query(default=100, ge=1, le=500)):
    _bootstrap_patient_schema()
    with closing(_db()) as db:
        ensure_schema(db)
        clauses, values = [], []
        for column, value in (("patient_id", patient_id), ("patient_code", patient_code),
                              ("model_name", model_name)):
            if value is not None:
                clauses.append(f"{column}=?")
                values.append(value)
        where = " WHERE " + " AND ".join(clauses) if clauses else ""
        rows = db.execute("SELECT * FROM model_monitor_sessions" + where +
                          " ORDER BY started_at DESC LIMIT ?", (*values, limit)).fetchall()
        result = []
        for row in rows:
            item = dict(row)
            try:
                item["metadata"] = json.loads(item["metadata"] or "{}")
            except (TypeError, json.JSONDecodeError):
                item["metadata"] = {}
            result.append(item)
        return result
