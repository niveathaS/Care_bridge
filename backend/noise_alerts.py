"""Development-only microphone level notifications. dBFS is not acoustic dB SPL."""
from contextlib import closing
from math import isfinite
from uuid import uuid4

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field
from care_workflow import connect, now

router = APIRouter(prefix="/care/noise-alerts", tags=["Microphone level review"])
DEFAULT_THRESHOLD = -20.0
HOLD_SECONDS = 1.5
RELEASE_SECONDS = 1.0


class NoiseMonitor:
    def __init__(self, threshold=DEFAULT_THRESHOLD):
        self.threshold = threshold
        self.reset()

    def reset(self):
        self.last_at = self.level = self.high_since = self.low_since = None
        self.peak = None
        self.active = False
        self.pending = None

    def update(self, level, timestamp):
        if not isfinite(level) or not -100 <= level <= 0:
            raise ValueError("Invalid digital audio level.")
        if self.last_at is not None and (timestamp < self.last_at or timestamp - self.last_at > 1.25):
            self.high_since = self.low_since = self.peak = None
        self.last_at, self.level = timestamp, level
        if self.pending:
            return self.pending
        if self.active:
            if level <= self.threshold - 4:
                if self.low_since is None:
                    self.low_since = timestamp
                if timestamp - self.low_since >= RELEASE_SECONDS:
                    self.active = False
                    self.low_since = None
            else:
                self.low_since = None
            return None
        if level < self.threshold:
            self.high_since = self.peak = None
            return None
        if self.high_since is None:
            self.high_since, self.peak = timestamp, level
        self.peak = max(self.peak, level)
        if timestamp - self.high_since >= HOLD_SECONDS:
            self.pending = {"event_id": str(uuid4()), "level": round(self.peak, 1),
                            "threshold": self.threshold, "duration": HOLD_SECONDS}
            self.active = True
            self.high_since = self.peak = None
            return self.pending
        return None

    def saved(self):
        self.pending = None

    def status(self, timestamp):
        fresh = self.last_at is not None and 0 <= timestamp - self.last_at <= 2
        return {"monitoring": fresh, "level_dbfs": round(self.level, 1) if fresh else None,
                "threshold_dbfs": self.threshold, "hold_seconds": HOLD_SECONDS}


def initialize(db):
    db.execute("""CREATE TABLE IF NOT EXISTS noise_alerts (
        id TEXT PRIMARY KEY, patient_id INTEGER NOT NULL REFERENCES patients(id),
        session_id TEXT NOT NULL, level REAL NOT NULL, threshold REAL NOT NULL,
        duration REAL NOT NULL, created TEXT NOT NULL, acknowledged TEXT
    )""")
    columns = {row["name"] for row in db.execute("PRAGMA table_info(noise_alerts)")}
    if "resolved_at" not in columns:
        db.execute("ALTER TABLE noise_alerts ADD COLUMN resolved_at TEXT")
        db.execute("UPDATE noise_alerts SET resolved_at=acknowledged WHERE acknowledged IS NOT NULL")
    db.commit()


def record(patient_id, session_id, event):
    with closing(connect()) as db:
        initialize(db)
        with db:
            db.execute("INSERT OR IGNORE INTO noise_alerts(id,patient_id,session_id,level,threshold,duration,created) "
                       "VALUES(?,?,?,?,?,?,?)",
                       (event["event_id"], patient_id, str(session_id), event["level"],
                        event["threshold"], event["duration"], now()))


@router.get("")
def list_noise_alerts(queue: bool = False):
    with closing(connect()) as db:
        initialize(db)
        return [dict(row) for row in db.execute(
            "SELECT n.*, p.name, p.room FROM noise_alerts n JOIN patients p ON p.id=n.patient_id "
            "WHERE (?=0 OR n.resolved_at IS NULL) ORDER BY n.created DESC LIMIT ?", (int(queue), -1 if queue else 100))]


class Acknowledge(BaseModel):
    acknowledged: bool = Field(default=True)


@router.post("/{alert_id}/acknowledge")
def acknowledge(alert_id: str, data: Acknowledge):
    if not data.acknowledged:
        raise HTTPException(400, "Acknowledgement required.")
    with closing(connect()) as db:
        initialize(db)
        with db:
            row = db.execute("SELECT id FROM noise_alerts WHERE id=?", (alert_id,)).fetchone()
            if not row:
                raise HTTPException(404, "Noise alert not found.")
            db.execute("UPDATE noise_alerts SET acknowledged=COALESCE(acknowledged,?) WHERE id=?", (now(), alert_id))
        return dict(db.execute("SELECT * FROM noise_alerts WHERE id=?", (alert_id,)).fetchone())


@router.post("/{alert_id}/resolve")
def resolve_noise_alert(alert_id: str):
    with closing(connect()) as db:
        initialize(db)
        with db:
            row = db.execute("SELECT acknowledged FROM noise_alerts WHERE id=?", (alert_id,)).fetchone()
            if not row:
                raise HTTPException(404, "Noise alert not found.")
            if not row["acknowledged"]:
                raise HTTPException(409, "Acknowledge the alert before resolving it.")
            db.execute("UPDATE noise_alerts SET resolved_at=COALESCE(resolved_at,?) WHERE id=?", (now(), alert_id))
    return {"resolved": True}