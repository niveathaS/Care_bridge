"""Web adapter for the tested standalone bedside face monitor."""
import sys
import threading
import time
from pathlib import Path
from uuid import UUID

import cv2
from fastapi import APIRouter, HTTPException
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field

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


class StartRequest(BaseModel):
    patient: str = Field(default="TEST-01", min_length=1, max_length=32)
    camera: int = Field(default=0, ge=0, le=8)


class BaselineRequest(BaseModel):
    action: str = Field(pattern="^(record|accept|retry)$")


def _preview(frame, face):
    view = et.face_view(frame, face, 960)
    ok, encoded = cv2.imencode(".jpg", view, [cv2.IMWRITE_JPEG_QUALITY, 82])
    return encoded.tobytes() if ok else None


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
    global event_log_path, shown_reading, report_files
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
                    active_session.alert(new)
                    next_sound = now
                if alerts.active and now >= next_sound:
                    ft.sound()
                    next_sound = now + (5 if alerts.active["level"] == "CHECK NOW" else 20)
                if now >= next_second:
                    active_session.second(active_monitor, alerts)
                    next_second = max(next_second + 1, now)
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


@router.post("/start")
def start(data: StartRequest):
    global worker, patient_code, monitor, alerts, session, latest_jpeg, last_report
    global baseline_action, pending_baseline, baseline_warning, baseline_error, last_update
    global event_log_path, shown_reading, report_files
    with lock:
        if worker and worker.is_alive():
            raise HTTPException(409, "The face monitor camera is already active.")
        patient_code = data.patient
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
        return {"running": True, "patient": patient_code, "face": face, "alert": dict(alerts.active) if alerts.active else None,
                "baseline_waiting": pending_baseline is not None, "baseline_warning": baseline_warning,
                "baseline_error": baseline_error, "has_frame": latest_jpeg is not None and age < 2}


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
    with lock:
        if alerts.active:
            alerts.answer(time.monotonic())
            if session:
                session.answered(time.monotonic())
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
