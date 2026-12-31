"""Web adapter for the tested standalone bedside face monitor."""
import sys
import threading
import time
import json
from contextlib import closing
from datetime import datetime, timezone
from pathlib import Path
from uuid import UUID, uuid4

import cv2
from fastapi import APIRouter, HTTPException
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field
from care_workflow import connect
import model_outputs

RUNTIME = Path(__file__).with_name("face_tracker_runtime")
sys.path.insert(0, str(RUNTIME))
import eye_tracker as et
import face_tracker as ft

router = APIRouter(prefix="/care/face-monitor", tags=["Face monitor"])
lock = threading.RLock()
stop_event = threading.Event()
worker = None
camera = None
session = None
monitor = None
alerts = ft.Alerts()
patient_code = "TEST-01"
latest_jpeg = None
last_update = 0.0
baseline_action = None
pending_baseline = None
baseline_warning = False
baseline_error = None
last_report = ""
report_files = {}
event_log_path = None
shown_reading = None
report_folder = RUNTIME / "reports"
active_alert_id = None
patient_record_id = None
alert_store_error = None
output_session_id = None


class StartRequest(BaseModel):
    patient: str = Field(default="TEST-01", min_length=1, max_length=32)
    camera: int = Field(default=0, ge=0, le=8)
    patient_id: int | None = Field(default=None, gt=0)


class BaselineRequest(BaseModel):
    action: str = Field(pattern="^(record|accept|retry)$")


def ensure_alert_table(db):
    db.execute("""CREATE TABLE IF NOT EXISTS face_monitor_alerts (
        id TEXT PRIMARY KEY,
        patient_id INTEGER REFERENCES patients(id),
        patient_code TEXT NOT NULL,
        level TEXT NOT NULL,
        reason TEXT NOT NULL,
        created TEXT NOT NULL,
        acknowledged INTEGER NOT NULL DEFAULT 0,
        acknowledged_at TEXT,
        score INTEGER,
        feeling TEXT,
        movements TEXT NOT NULL DEFAULT '[]',
        duration_seconds REAL,
        pain_percent REAL
    )""")
    columns = {row["name"] for row in db.execute("PRAGMA table_info(face_monitor_alerts)")}
    for name, kind in (("score", "INTEGER"), ("feeling", "TEXT"),
                       ("movements", "TEXT NOT NULL DEFAULT '[]'"),
                       ("duration_seconds", "REAL"), ("pain_percent", "REAL")):
        if name not in columns:
            db.execute(f"ALTER TABLE face_monitor_alerts ADD COLUMN {name} {kind}")
    if "resolved_at" not in columns:
        db.execute("ALTER TABLE face_monitor_alerts ADD COLUMN resolved_at TEXT")
        db.execute("UPDATE face_monitor_alerts SET resolved_at=COALESCE(acknowledged_at,created) WHERE acknowledged=1")
    db.commit()


def store_nurse_alert(alert_id, patient_id, code, alert):
    created = datetime.now(timezone.utc).isoformat(timespec="seconds")
    with closing(connect()) as db, db:
        ensure_alert_table(db)
        db.execute("""INSERT INTO face_monitor_alerts
            (id, patient_id, patient_code, level, reason, created, score, feeling, movements, duration_seconds, pain_percent)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
            (alert_id, patient_id, code, alert["level"], alert["reason"], created,
             alert.get("score"), alert.get("feeling"), json.dumps(alert.get("movements", [])),
             alert.get("duration_seconds"), alert.get("pain_percent")))


def acknowledge_nurse_alert(alert_id):
    stamp = datetime.now(timezone.utc).isoformat(timespec="seconds")
    with closing(connect()) as db, db:
        ensure_alert_table(db)
        cursor = db.execute("""UPDATE face_monitor_alerts SET acknowledged=1,
                               acknowledged_at=COALESCE(acknowledged_at, ?)
                               WHERE id=?""", (stamp, alert_id))
        return cursor.rowcount > 0


def list_nurse_alerts(queue=False):
    with closing(connect()) as db:
        ensure_alert_table(db)
        rows = db.execute("""SELECT a.id, a.patient_id, a.patient_code, a.level, a.reason,
                                   a.created, a.acknowledged, a.acknowledged_at,
                                   a.score, a.feeling, a.movements,
                                   a.duration_seconds, a.pain_percent, a.resolved_at,
                                   p.name, p.room
                            FROM face_monitor_alerts a
                            LEFT JOIN patients p ON p.id=a.patient_id
                            WHERE (?=0 OR a.resolved_at IS NULL) ORDER BY a.acknowledged ASC, a.created DESC LIMIT ?""", (int(queue), -1 if queue else 100)).fetchall()
        items = []
        for row in rows:
            item = dict(row)
            try:
                item["movements"] = json.loads(item.get("movements") or "[]")
            except (TypeError, json.JSONDecodeError):
                item["movements"] = []
            items.append(item)
        return items


def _preview(frame, face):
    view = et.face_view(frame, face, 960)
    ok, encoded = cv2.imencode(".jpg", view, [cv2.IMWRITE_JPEG_QUALITY, 82])
    return encoded.tobytes() if ok else None


def _face_output(face, active_monitor):
    """Build standardized facial fields from measurements already in use."""
    features = {
        "face_detected": face is not None,
        "face_confidence": None,
        "eye_aspect_ratio": None,
        "mouth_aspect_ratio": None,
        "eyebrow_distance": None,
        "facial_movement_score": None,
        "expression_features": {},
        "face_orientation": None,
        "face_score": None,
        "face_state": "NO FACE",
        "expression_label": "NO FACE",
        "movement_labels": [],
        "expression_strengths": {},
        "pain_meter_percent": None,
    }
    if face is None:
        return features, "No face landmarks detected", "unavailable"

    p = face.points
    def dist(first, second):
        return float(((p[first][0] - p[second][0]) ** 2 +
                      (p[first][1] - p[second][1]) ** 2) ** 0.5)

    eye_widths = [max(dist(33, 133), 1e-6), max(dist(362, 263), 1e-6)]
    eye_openings = [
        (dist(159, 145) + dist(158, 153)) / (2 * eye_widths[0]),
        (dist(386, 374) + dist(385, 380)) / (2 * eye_widths[1]),
    ]
    brow_y = float(p[[70, 63, 105, 336, 296, 334], 1].mean())
    eye_y = float(p[[33, 133, 362, 263], 1].mean())
    features.update({
        "eye_aspect_ratio": sum(eye_openings) / 2,
        "mouth_aspect_ratio": dist(13, 14) / max(dist(61, 291), 1e-6),
        "eyebrow_distance": abs(brow_y - eye_y) / max(sum(eye_widths) / 2, 1e-6),
        "facial_movement_score": float(active_monitor.score),
        "expression_features": {name: float(value) for name, value in face.shapes.items()},
        "face_orientation": face.matrix.tolist(),
        "face_score": int(active_monitor.face_score),
        "face_state": str(active_monitor.state),
        "expression_label": str(active_monitor.feeling),
        "movement_labels": list(active_monitor.movements),
        "expression_strengths": {name: float(value) for name, value in active_monitor.strengths.items()},
        "pain_meter_percent": round(float(active_monitor.strengths.get("PAIN", 0.0)) * 100, 1),
    })
    return features, "Face landmarks detected; model confidence is not supplied", "successful"


def _baseline(cam):
    samples, started = [], time.monotonic()
    while time.monotonic() - started < 8 and (time.monotonic() - started < 3 or len(samples) < 10):
        frame, face = cam.read()
        if face and (not face.eyes_closed or time.monotonic() - started > 8):
            samples.append(et.movement_levels(face))
        with lock:
            global latest_jpeg
            latest_jpeg = _preview(frame, face)
        if stop_event.is_set():
            return None
    if len(samples) < 10:
        raise RuntimeError("Face was not visible long enough. Adjust the camera and try again.")
    relaxed = {key: float(et.np.median([row[key] for row in samples])) for key in et.MOVEMENTS}
    questionable = (relaxed["brow lowered"] > .35 or relaxed["mouth open"] > .35
                    or relaxed["eyes tightened"] > .75)
    return relaxed, questionable


def _run(camera_index):
    global camera, monitor, session, alerts, latest_jpeg, last_update
    global baseline_action, pending_baseline, baseline_warning, baseline_error, last_report
    global event_log_path, shown_reading, report_files, active_alert_id, alert_store_error
    global output_session_id
    cam = None
    next_second = time.monotonic()
    next_sound = 0.0
    try:
        cam = et.FaceCamera(camera_index)
        with lock:
            camera = cam
        while not stop_event.is_set():
            with lock:
                action = baseline_action
                baseline_action = None
            if action in ("record", "retry"):
                try:
                    value, warning = _baseline(cam)
                    with lock:
                        pending_baseline, baseline_warning = value, warning
                        baseline_error = None
                        if not warning:
                            monitor = et.ExpressionMonitor(value)
                            pending_baseline = None
                            if session is None:
                                session = ft.Session(patient_code, folder=report_folder)
                                event_log_path = Path(f"{session.base}.log")
                                shown_reading = None
                                alerts = ft.Alerts()
                                next_second = time.monotonic()
                except Exception as exc:
                    with lock:
                        baseline_error = str(exc)
            with lock:
                waiting = pending_baseline is not None
                active_monitor = monitor
            if waiting:
                frame, face = cam.read()
                with lock:
                    latest_jpeg = _preview(frame, face)
                    last_update = time.monotonic()
                time.sleep(.03)
                continue
            frame, face = cam.read()
            now = time.monotonic()
            with lock:
                latest_jpeg = None
                active_monitor = monitor
                active_session = session
            if active_monitor is not None and active_session is not None:
                active_monitor.update(face, now)
                new = alerts.update(active_monitor, now)
                if new:
                    new["score"] = active_monitor.face_score if active_monitor.state != "NO FACE" else None
                    new["feeling"] = active_monitor.feeling
                    new["movements"] = list(active_monitor.movements)
                    new["duration_seconds"] = ft.RULES[new["reason"]][1]
                    new["pain_percent"] = round(active_monitor.strengths.get("PAIN", 0.0) * 100, 1)
                    active_session.alert(new)
                    alert_id = uuid4().hex
                    new["id"] = alert_id
                    with lock:
                        active_alert_id = alert_id
                    try:
                        store_nurse_alert(alert_id, patient_record_id, patient_code, new)
                        with lock:
                            alert_store_error = None
                    except Exception as exc:
                        with lock:
                            alert_store_error = str(exc)
                    next_sound = now
                if alerts.active and now >= next_sound:
                    ft.sound()
                    next_sound = now + (5 if alerts.active["level"] == "CHECK NOW" else 20)
                if now >= next_second:
                    active_session.second(active_monitor, alerts)
                    output_id = output_session_id
                    next_second = max(next_second + 1, now)
                else:
                    output_id = None
                if output_id:
                    try:
                        output_features, quality, output_status = _face_output(face, active_monitor)
                        model_outputs.record(output_id, "facial_behaviour", output_features,
                                             patient_id=patient_record_id, patient_code=patient_code,
                                             data_quality=quality, status=output_status, duration=1.0)
                    except Exception as exc:
                        with lock:
                            alert_store_error = f"Observation storage failed: {exc}"
                reading = (active_monitor.face_score, active_monitor.feeling)
                with lock:
                    if event_log_path is None:
                        event_log_path = Path(f"{active_session.base}.log")
                    log_path = event_log_path
                if reading != shown_reading:
                    shown_reading = reading
                    score_name = ft.SCORE_WORDS[active_monitor.face_score]
                    movement = ", ".join(active_monitor.movements)
                    line = (f"{time.strftime('%H:%M:%S')}  score {score_name:<11} "
                            f"looks {active_monitor.feeling:<18} {movement}").rstrip()
                    with log_path.open("a", encoding="utf-8") as output:
                        output.write(line + "\n")
                rendered = ft.draw(et.screen_size(), frame, face, active_monitor, alerts, patient_code, False)
                ok, encoded = cv2.imencode(".jpg", rendered, [cv2.IMWRITE_JPEG_QUALITY, 78])
                with lock:
                    latest_jpeg = encoded.tobytes() if ok else None
                    last_update = now
            else:
                with lock:
                    latest_jpeg = _preview(frame, face)
                    last_update = now
            time.sleep(.01)
    except Exception as exc:
        with lock:
            baseline_error = str(exc)
    finally:
        if cam:
            cam.close()
        with lock:
            camera = None
            if session:
                if event_log_path:
                    with Path(event_log_path).open("a", encoding="utf-8") as output:
                        output.write("Monitoring ended.\n")
                base = session.base
                last_report = session.close()
                report_files = {"csv": str(base.with_suffix(".csv")),
                                "log": str(base.with_suffix(".log")),
                                "summary": str(base) + "_summary.txt"}
                session = None
            monitor = None
        if output_session_id:
            try:
                if baseline_error:
                    error_features, _, _ = _face_output(None, None)
                    model_outputs.record(output_session_id, "facial_behaviour", error_features,
                                         patient_id=patient_record_id, patient_code=patient_code,
                                         data_quality=baseline_error, status="error", duration=0.0)
                model_outputs.end_session(output_session_id,
                                          status="error" if baseline_error else "completed",
                                          summary=last_report)
            except Exception as exc:
                with lock:
                    alert_store_error = f"Session storage failed: {exc}"


@router.post("/start")
def start(data: StartRequest):
    global worker, patient_code, monitor, alerts, session, latest_jpeg, last_report
    global baseline_action, pending_baseline, baseline_warning, baseline_error, last_update
    global event_log_path, shown_reading, report_files, active_alert_id, patient_record_id, alert_store_error
    global output_session_id
    if data.patient_id is not None:
        with closing(connect()) as db:
            row = db.execute("SELECT room FROM patients WHERE id=?", (data.patient_id,)).fetchone()
        if not row:
            raise HTTPException(404, "Patient record not found.")
    with lock:
        if worker and worker.is_alive():
            raise HTTPException(409, "The face monitor camera is already active.")
        try:
            new_output_session = model_outputs.start_session("facial_behaviour", data.patient_id, data.patient)
        except Exception as exc:
            raise HTTPException(503, "Could not create the face-monitor database session.") from exc
        patient_code = data.patient
        patient_record_id = data.patient_id
        output_session_id = new_output_session
        active_alert_id = None
        alert_store_error = None
        monitor = session = None
        alerts = ft.Alerts()
        latest_jpeg = None
        last_report = ""
        baseline_action = pending_baseline = baseline_error = None
        baseline_warning = False
        last_update = 0.0
        event_log_path = None
        shown_reading = None
        report_files = {}
        stop_event.clear()
        worker = threading.Thread(target=_run, args=(data.camera,), daemon=True)
        worker.start()
    return {"started": True, "patient": patient_code}


@router.post("/baseline")
def baseline(data: BaselineRequest):
    global baseline_action, pending_baseline, baseline_warning, baseline_error, monitor, session
    global event_log_path, shown_reading
    with lock:
        if not worker or not worker.is_alive():
            raise HTTPException(409, "Start the camera first.")
        if data.action == "accept":
            if pending_baseline is None:
                raise HTTPException(409, "There is no baseline waiting for approval.")
            monitor = et.ExpressionMonitor(pending_baseline)
            pending_baseline = None
            baseline_warning = False
            if session is None:
                session = ft.Session(patient_code, folder=report_folder)
                event_log_path = Path(f"{session.base}.log")
                shown_reading = None
            return {"recording": False, "monitoring": True}
        pending_baseline = None
        baseline_warning = False
        baseline_error = None
        baseline_action = data.action
    return {"recording": True, "seconds": 3}


@router.get("/status")
def status():
    with lock:
        if not worker or not worker.is_alive():
            return {"running": False, "report": last_report, "error": baseline_error}
        age = time.monotonic() - last_update
        face = None
        if monitor is not None:
            face = {"score": monitor.face_score, "feeling": monitor.feeling, "state": monitor.state,
                    "movements": list(monitor.movements), "strengths": dict(monitor.strengths)}
        active_alert = dict(alerts.active) if alerts.active else None
        if active_alert and active_alert_id:
            active_alert["id"] = active_alert_id
        return {"running": True, "patient": patient_code, "patient_id": patient_record_id, "face": face, "alert": active_alert,
                "baseline_waiting": pending_baseline is not None, "baseline_warning": baseline_warning,
                "baseline_error": baseline_error, "alert_store_error": alert_store_error,
                "has_frame": latest_jpeg is not None and age < 2}


@router.get("/video")
def video():
    def frames():
        previous = None
        while True:
            with lock:
                if not worker or not worker.is_alive():
                    return
                frame = latest_jpeg
            if frame is not None and frame is not previous:
                previous = frame
                yield b"--frame\r\nContent-Type: image/jpeg\r\n\r\n" + frame + b"\r\n"
            time.sleep(.05)
    return StreamingResponse(frames(), media_type="multipart/x-mixed-replace; boundary=frame",
                             headers={"Cache-Control": "no-store"})


@router.post("/acknowledge")
def acknowledge():
    global active_alert_id
    with lock:
        alert_id = active_alert_id
        if alerts.active:
            alerts.answer(time.monotonic())
            if session:
                session.answered(time.monotonic())
            active_alert_id = None
    acknowledged = acknowledge_nurse_alert(alert_id) if alert_id else False
    return {"acknowledged": acknowledged}


@router.get("/alerts")
def nurse_alerts(queue: bool = False):
    try:
        return list_nurse_alerts(queue)
    except Exception as exc:
        raise HTTPException(503, "Nurse alert history is unavailable.") from exc


@router.post("/alerts/{alert_id}/acknowledge")
def acknowledge_from_nurse(alert_id: str):
    global active_alert_id
    acknowledged = acknowledge_nurse_alert(alert_id)
    with lock:
        if active_alert_id == alert_id and alerts.active:
            alerts.answer(time.monotonic())
            if session:
                session.answered(time.monotonic())
            active_alert_id = None
    if not acknowledged:
        raise HTTPException(404, "Alert was already acknowledged or no longer exists.")
    return {"acknowledged": True}


@router.post("/stop")
def stop():
    global worker
    stop_event.set()
    current = worker
    if current:
        current.join(timeout=8)
    with lock:
        summary = last_report
        files = dict(report_files)
        done = not current or not current.is_alive()
        if done:
            worker = None
    return {"stopped": done, "report": summary, "files": files}


@router.post("/alerts/{alert_id}/resolve")
def resolve_nurse_alert(alert_id: str):
    stamp = datetime.now(timezone.utc).isoformat(timespec="seconds")
    with closing(connect()) as db, db:
        ensure_alert_table(db)
        row = db.execute("SELECT acknowledged FROM face_monitor_alerts WHERE id=?", (alert_id,)).fetchone()
        if not row:
            raise HTTPException(404, "Face monitor alert not found")
        if not row["acknowledged"]:
            raise HTTPException(409, "Acknowledge the alert before resolving it")
        db.execute("UPDATE face_monitor_alerts SET resolved_at=COALESCE(resolved_at,?) WHERE id=?", (stamp, alert_id))
    return {"resolved": True}