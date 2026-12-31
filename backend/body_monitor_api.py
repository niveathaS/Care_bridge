"""Separate local webcam body/breathing monitor adapter for the CareBridge UI."""
import json
import sys
import threading
import time
from contextlib import closing
from datetime import datetime, timezone
from pathlib import Path
from uuid import uuid4

import cv2
from fastapi import APIRouter, HTTPException
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field

from care_workflow import connect
import model_outputs

ROOT = Path(__file__).parent
RUNTIME = ROOT / "body_monitor_runtime"
FACE_RUNTIME = ROOT / "face_tracker_runtime"
sys.path.insert(0, str(FACE_RUNTIME))
sys.path.insert(0, str(RUNTIME))
import eye_tracker as et
import body_monitor as bm

router = APIRouter(prefix="/care/body-monitor", tags=["Body monitor"])
lock = threading.RLock()
stop_event = threading.Event()
worker = None
camera = None
patient_code = "BED-12"
patient_id = None
latest_jpeg = None
last_frame_at = 0.0
current = {"running": False, "configured": False, "status": "Camera off"}
last_report = ""
report_files = {}
report = None
active_alert = None
alarm_instance = None
eye_closed_total = 0.0
eye_closed_since = None
eye_closed_longest = 0.0
last_eye_time = None
output_session_id = None


class StartRequest(BaseModel):
    patient: str = Field(default="BED-12", min_length=1, max_length=32)
    patient_id: int | None = Field(default=None, gt=0)
    camera: int = Field(default=0, ge=0, le=8)


def _init_alerts(db):
    db.execute("""CREATE TABLE IF NOT EXISTS body_monitor_alerts (
        id TEXT PRIMARY KEY, patient_id INTEGER REFERENCES patients(id), patient_code TEXT NOT NULL,
        level TEXT NOT NULL, reason TEXT NOT NULL, created TEXT NOT NULL,
        acknowledged INTEGER NOT NULL DEFAULT 0, acknowledged_at TEXT,
        details TEXT NOT NULL DEFAULT '{}')""")
    columns = {row["name"] for row in db.execute("PRAGMA table_info(body_monitor_alerts)")}
    if "resolved_at" not in columns:
        db.execute("ALTER TABLE body_monitor_alerts ADD COLUMN resolved_at TEXT")
        db.execute("UPDATE body_monitor_alerts SET resolved_at=COALESCE(acknowledged_at,created) WHERE acknowledged=1")
    db.commit()


def _save_alert(alert):
    global active_alert
    alert_id = uuid4().hex
    created = datetime.now(timezone.utc).isoformat(timespec="seconds")
    with closing(connect()) as db, db:
        _init_alerts(db)
        db.execute("INSERT INTO body_monitor_alerts(id,patient_id,patient_code,level,reason,created,details) VALUES(?,?,?,?,?,?,?)",
                   (alert_id, patient_id, patient_code, alert["level"], alert["reason"], created,
                    json.dumps({"duration_seconds": bm.RULES[alert["reason"]][1]})))
    with lock:
        active_alert = {**alert, "id": alert_id, "created": created, "acknowledged": False}


def _movement_event_count(history, now, window=60.0):
    recent = [moving for stamp, moving in history if now - stamp <= window]
    previous = False
    count = 0
    for moving in recent:
        if moving and not previous:
            count += 1
        previous = moving
    return count


def _run(camera_index):
    global camera, latest_jpeg, current, last_report, report_files, report, last_frame_at
    global eye_closed_total, eye_closed_since, eye_closed_longest, last_eye_time
    global alarm_instance
    global output_session_id
    cam = None
    local_report = None
    try:
        cam = et.FaceCamera(camera_index)
        with lock:
            camera = cam
            current = {"running": True, "configured": False, "status": "Select chest and bed areas in the camera selection windows."}
        # Keep the same tested ROI workflow as the Command Prompt monitor.
        chest, bed, head = bm.setup_boxes(cam)
        session_start = time.monotonic()
        body = bm.Body(chest, bed, head, now=session_start)
        local_report = bm.Report(patient_code, folder=RUNTIME / "reports")
        alarm = bm.Alarm()
        with lock:
            alarm_instance = alarm
        eye_closed_total, eye_closed_since, eye_closed_longest, last_eye_time = 0.0, None, 0.0, None
        with lock:
            report = local_report
            current = {"running": True, "configured": True, "status": "Monitoring"}
        next_second = session_start
        eyes_open_still_since = None
        while not stop_event.is_set():
            frame, face = cam.read()
            now = time.monotonic()
            body.update(frame, face, now)
            if face is not None and face.eyes_closed and body.status != "CAMERA UNAVAILABLE":
                if eye_closed_since is None:
                    eye_closed_since = now
                if last_eye_time is not None:
                    eye_closed_total += max(0, now - last_eye_time)
                eye_closed_longest = max(eye_closed_longest, now - eye_closed_since)
            else:
                eye_closed_since = None
            last_eye_time = now
            eyes_open_and_visible = (face is not None and not face.eyes_closed
                                     and body.status != "CAMERA UNAVAILABLE")
            if eyes_open_and_visible and body.movement == "STILL":
                if eyes_open_still_since is None:
                    eyes_open_still_since = now
            else:
                eyes_open_still_since = None
            checks = bm.conditions(body, now)
            checks["NO MOVEMENT WITH EYES OPEN"] = (
                eyes_open_still_since is not None and now - eyes_open_still_since >= 30
            )
            new_alert = alarm.update(checks, now)
            if new_alert:
                try:
                    _save_alert(new_alert)
                    local_report.alert(new_alert)
                except Exception as exc:
                    with lock:
                        current["alert_error"] = str(exc)
            if now >= next_second:
                local_report.second(body, alarm, now)
                output_id = output_session_id
                next_second = now + 1
            else:
                output_id = None
            if output_id:
                try:
                    camera_available = body.status != "CAMERA UNAVAILABLE" and body.previous is not None
                    breath_score = (float(body.breathing.strength(12))
                                    if body.breathing.span() >= 12 and body.movement != "LARGE" else None)
                    model_outputs.record(output_id, "body_movement_breathing", {
                        "body_detected": None,
                        "pose_confidence": None,
                        "movement_score": float(body.level),
                        "movement_frequency": _movement_event_count(body.history, now),
                        "movement_direction": None,
                        "keypoint_visibility": None,
                        "breathing_movement_score": breath_score,
                        "estimated_breathing_rate": body.rate,
                        "movement_label": body.movement,
                        "breathing_status": body.status,
                        "eyes_open": bool(face is not None and not face.eyes_closed),
                        "eye_observation": ("eyes-closed observation only" if face is not None and face.eyes_closed
                                            else "eyes open" if face is not None else "face unavailable"),
                    }, patient_id=patient_id, patient_code=patient_code,
                       data_quality=(f"{body.status}; bed-ROI motion is estimated, body presence is not independently detected"
                                     if camera_available else "Camera image unavailable"),
                       status=("successful" if camera_available else "unavailable"),
                       duration=1.0)
                except Exception as exc:
                    with lock:
                        current["output_store_error"] = str(exc)
            if alarm.active:
                cv2.putText(frame, f"{alarm.active['level']}: {alarm.active['reason']}", (20, 40),
                            cv2.FONT_HERSHEY_SIMPLEX, 0.8, (0, 0, 255), 2)
            view = bm.draw(et.screen_size(), frame, body, alarm, patient_code)
            ok, encoded = cv2.imencode(".jpg", view, [cv2.IMWRITE_JPEG_QUALITY, 78])
            with lock:
                if ok:
                    latest_jpeg = encoded.tobytes()
                    last_frame_at = time.monotonic()
                current.update({"running": True, "configured": True, "status": body.status,
                                "breaths_per_minute": body.rate, "movement": body.movement,
                                "movement_percent": round(body.level * 100, 1),
                                "head_far": body.head_far,
                                "eyes_closed": bool(face and face.eyes_closed),
                                "eyes_closed_seconds": round(eye_closed_longest, 1),
                                "eye_observation": ("Sustained eyes closed; sleep status unknown"
                                    if eye_closed_longest >= 30 else "No sustained eye closure observed"),
                                "alert": active_alert})
            time.sleep(0.03)
    except Exception as exc:
        with lock:
            current = {**current, "running": False, "status": f"Monitor stopped: {exc}"}
    finally:
        if cam:
            cam.close()
        if local_report:
            try:
                summary = local_report.close()
                summary += ("\n\nEye closure observation (not a sleep diagnosis):\n"
                            f"  Longest sustained eyes-closed interval: {bm.span_text(eye_closed_longest)}\n"
                            f"  Total eyes-closed observation: {bm.span_text(eye_closed_total)}\n"
                            "  A camera cannot determine sleep from eye closure alone.\n")
                Path(str(local_report.base) + "_summary.txt").write_text(summary + "\n", encoding="utf-8")
                with lock:
                    last_report = summary
                    report_files = {"csv": str(local_report.base.with_suffix(".csv")),
                                    "summary": str(local_report.base) + "_summary.txt"}
            except Exception:
                pass
        with lock:
            camera = None
            report = None
            latest_jpeg = None
            current = {**current, "running": False}
        if output_session_id:
            try:
                failure = current.get("status", "")
                if failure.startswith("Monitor stopped:"):
                    model_outputs.record(output_session_id, "body_movement_breathing", {
                        "body_detected": False, "pose_confidence": None,
                        "movement_score": None, "movement_frequency": None,
                        "movement_direction": None, "keypoint_visibility": None,
                        "breathing_movement_score": None, "estimated_breathing_rate": None,
                        "movement_label": "UNKNOWN", "breathing_status": "ERROR",
                        "eyes_open": None, "eye_observation": "unavailable",
                    }, patient_id=patient_id, patient_code=patient_code,
                       data_quality=failure, status="error", duration=0.0)
                model_outputs.end_session(output_session_id,
                                          status="error" if failure.startswith("Monitor stopped:") else "completed",
                                          summary=last_report,
                                          metadata={"eye_closed_seconds": round(eye_closed_total, 3),
                                                    "longest_eye_closed_seconds": round(eye_closed_longest, 3)})
            except Exception as exc:
                with lock:
                    current["output_store_error"] = str(exc)


@router.post("/start")
def start(data: StartRequest):
    global worker, patient_code, patient_id, latest_jpeg, last_report, report_files, active_alert
    global output_session_id
    if data.patient_id is not None:
        with closing(connect()) as db:
            if not db.execute("SELECT 1 FROM patients WHERE id=?", (data.patient_id,)).fetchone():
                raise HTTPException(404, "Patient record not found.")
    with lock:
        if worker and worker.is_alive():
            raise HTTPException(409, "The body monitor camera is already active.")
        try:
            new_output_session = model_outputs.start_session("body_movement_breathing", data.patient_id, data.patient)
        except Exception as exc:
            raise HTTPException(503, "Could not create the body-monitor database session.") from exc
        patient_code, patient_id = data.patient, data.patient_id
        output_session_id = new_output_session
        latest_jpeg, last_report, report_files, active_alert = None, "", {}, None
        stop_event.clear()
        worker = threading.Thread(target=_run, args=(data.camera,), daemon=True)
        worker.start()
    return {"started": True, "patient": patient_code}


@router.get("/status")
def status():
    with lock:
        return {**current, "report": last_report, "report_files": report_files,
                "patient": patient_code, "patient_id": patient_id,
                "has_frame": latest_jpeg is not None and time.monotonic() - last_frame_at < 2,
                "alert": active_alert}


@router.get("/video")
def video():
    def stream():
        while True:
            with lock:
                frame = latest_jpeg
                running = bool(worker and worker.is_alive())
            if frame:
                yield b"--frame\r\nContent-Type: image/jpeg\r\n\r\n" + frame + b"\r\n"
            elif not running:
                break
            time.sleep(0.08)
    return StreamingResponse(stream(), media_type="multipart/x-mixed-replace; boundary=frame")


@router.get("/alerts")
def alerts(queue: bool = False):
    with closing(connect()) as db:
        _init_alerts(db)
        rows = db.execute("SELECT a.*,p.name,p.room FROM body_monitor_alerts a LEFT JOIN patients p ON p.id=a.patient_id WHERE (?=0 OR a.resolved_at IS NULL) ORDER BY a.acknowledged,a.created DESC LIMIT ?", (int(queue), -1 if queue else 100)).fetchall()
        return [dict(row) for row in rows]


@router.post("/alerts/{alert_id}/acknowledge")
def acknowledge(alert_id: str):
    global active_alert
    stamp = datetime.now(timezone.utc).isoformat(timespec="seconds")
    with closing(connect()) as db, db:
        _init_alerts(db)
        result = db.execute("UPDATE body_monitor_alerts SET acknowledged=1,acknowledged_at=? WHERE id=?", (stamp, alert_id))
        if not result.rowcount:
            raise HTTPException(404, "Body monitor alert not found")
    with lock:
        if active_alert and active_alert.get("id") == alert_id:
            active_alert = {**active_alert, "acknowledged": True}
            if alarm_instance:
                alarm_instance.answer(time.monotonic())
            if report:
                report.answered(time.monotonic())
    return {"acknowledged": True}


@router.post("/stop")
def stop():
    stop_event.set()
    with lock:
        current["status"] = "Stopping monitor…"
    if worker and worker.is_alive():
        worker.join(timeout=5)
    with lock:
        return {"stopped": not bool(worker and worker.is_alive()), "report": last_report,
                "report_files": report_files, "status": current.get("status")}


@router.post("/alerts/{alert_id}/resolve")
def resolve_body_alert(alert_id: str):
    stamp = datetime.now(timezone.utc).isoformat(timespec="seconds")
    with closing(connect()) as db, db:
        _init_alerts(db)
        row = db.execute("SELECT acknowledged FROM body_monitor_alerts WHERE id=?", (alert_id,)).fetchone()
        if not row:
            raise HTTPException(404, "Body monitor alert not found")
        if not row["acknowledged"]:
            raise HTTPException(409, "Acknowledge the alert before resolving it")
        db.execute("UPDATE body_monitor_alerts SET resolved_at=COALESCE(resolved_at,?) WHERE id=?", (stamp, alert_id))
    return {"resolved": True}