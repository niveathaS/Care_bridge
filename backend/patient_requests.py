"""Local webcam gaze estimation. Start only with an explicit user action."""
import threading
import time
import json
from collections import deque
from pathlib import Path
import cv2
import numpy as np
import mediapipe as mp
from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field
from uuid import UUID
from typing import Literal
from contextlib import closing
from care_workflow import connect
import model_outputs
from live_media import begin_session, end_session, publish_frame
from gaze_stability import fit_gaze
from gaze_tracking_v3 import Calibration, ExpressionMonitor, GazeFilter, Mapping, TRAIN_TARGETS, VALIDATION_TARGETS, measure
from gaze_switch import SwitchFilter, fit_switch

router = APIRouter(prefix="/patient-assist")
lock = threading.Lock()
stop = threading.Event()
worker = None
state = {"running": False, "point": None, "error": None, "captured": None, "sampling": False,
         "quality": "Waiting for face",
         "face_status": {"label": "NO FACE", "score": 0.0, "movements": []}}
samples = {}
capture = None
coefficients = None
scan_model = None
contact = 0
active_session = None
active_patient_id = None
output_session_id = None
last_processed = 0.0
calibration = Calibration()
guided_capture = None
targets = [(0.15,0.15),(0.85,0.15),(0.5,0.5),(0.15,0.85),(0.85,0.85)]

def calibration_table(db):
    db.execute("""CREATE TABLE IF NOT EXISTS patient_gaze_calibrations (
        patient_id INTEGER PRIMARY KEY REFERENCES patients(id), payload TEXT NOT NULL,
        created TEXT NOT NULL, updated TEXT NOT NULL
    )""")
    db.commit()

def load_saved_calibration(patient_id):
    with closing(connect()) as db:
        calibration_table(db)
        row = db.execute("SELECT payload,updated FROM patient_gaze_calibrations WHERE patient_id=?", (patient_id,)).fetchone()
    if not row:
        return Calibration(), None
    try:
        saved = json.loads(row["payload"])
        result = Calibration()
        result.reference = np.asarray(saved["reference"], dtype=float)
        result.head_reference = np.asarray(saved["head_reference"], dtype=float)
        model = saved["model"]
        result.model = Mapping(np.asarray(model["center"], dtype=float), np.asarray(model["weights"], dtype=float))
        result.model.offset = np.asarray(model["offset"], dtype=float)
        result.report = saved["report"]
        result.passed = True
        relaxed = saved.get("face_baseline")
        if relaxed:
            result.face_monitor = ExpressionMonitor(relaxed)
        return result, {"saved": True, "updated": row["updated"], "report": result.report}
    except (KeyError, TypeError, ValueError, json.JSONDecodeError):
        return Calibration(), None

def save_calibration(patient_id, calibrated, width, height):
    payload = {
        "version": 1,
        "reference": calibrated.reference.tolist(),
        "head_reference": calibrated.head_reference.tolist(),
        "model": {"center": calibrated.model.center.tolist(), "weights": calibrated.model.weights.tolist(),
                  "offset": calibrated.model.offset.tolist()},
        "report": calibrated.report,
        "screen": {"width": width, "height": height},
        "face_baseline": calibrated.face_monitor.relaxed if calibrated.face_monitor else None,
    }
    with closing(connect()) as db, db:
        calibration_table(db)
        stamp = time.strftime("%Y-%m-%dT%H:%M:%S%z")
        db.execute("""INSERT INTO patient_gaze_calibrations(patient_id,payload,created,updated)
                      VALUES(?,?,?,?) ON CONFLICT(patient_id) DO UPDATE SET payload=excluded.payload,updated=excluded.updated""",
                   (patient_id, json.dumps(payload), stamp, stamp))

def delete_saved_calibration(patient_id):
    with closing(connect()) as db, db:
        calibration_table(db)
        db.execute("DELETE FROM patient_gaze_calibrations WHERE patient_id=?", (patient_id,))

def features(face):
    def eye(iris, indices):
        x = np.mean([face[i].x for i in iris])
        y = np.mean([face[i].y for i in iris])
        a,b,c,d = [face[i] for i in indices]
        return ((x-min(a.x,b.x))/max(abs(a.x-b.x),.001),
                (y-min(c.y,d.y))/max(abs(c.y-d.y),.001))
    a = eye(range(468,473), [33,133,159,145])
    b = eye(range(473,478), [362,263,386,374])
    return np.array([(a[0]+b[0])/2,(a[1]+b[1])/2,1.0])


def _direction(point):
    if point is None:
        return None
    x, y = point
    horizontal = "left" if x < .34 else "right" if x > .66 else "center"
    vertical = "up" if y < .34 else "down" if y > .66 else "center"
    return "center" if horizontal == vertical == "center" else f"{vertical}-{horizontal}"

def loop(session_id):
    global capture, last_processed, guided_capture
    global output_session_id
    camera = detector = None
    last_frame_at = 0.0
    last_output_at = 0.0
    gaze_changes = deque()
    previous_gaze = None
    smoothing = GazeFilter()
    switch = SwitchFilter()
    try:
        from mediapipe.tasks import python
        from mediapipe.tasks.python import vision
        opts = vision.FaceLandmarkerOptions(base_options=python.BaseOptions(
            model_asset_path=str(Path(__file__).parent / "eye_tracking/face_landmarker.task")),
            running_mode=vision.RunningMode.VIDEO, num_faces=2,
            output_face_blendshapes=True, output_facial_transformation_matrixes=True)
        detector = vision.FaceLandmarker.create_from_options(opts)
        camera = cv2.VideoCapture(0, cv2.CAP_DSHOW)
        if not camera.isOpened():
            raise RuntimeError("Camera unavailable")
        while not stop.is_set() and time.monotonic()-contact < 60:
            ok, frame = camera.read()
            if not ok:
                raise RuntimeError("Camera frame unavailable")
            frame_time = time.monotonic()
            image = mp.Image(image_format=mp.ImageFormat.SRGB, data=cv2.cvtColor(frame,cv2.COLOR_BGR2RGB))
            result = detector.detect_for_video(image, time.monotonic_ns()//1000000)
            face = result.face_landmarks
            f = features(face[0]) if len(face)==1 and len(face[0])>=478 else None
            if len(face) == 1:
                shapes = ({c.category_name: c.score for c in result.face_blendshapes[0]}
                          if result.face_blendshapes else {})
                matrix = (result.facial_transformation_matrixes[0]
                          if result.facial_transformation_matrixes else None)
                eye, head, quality = measure(face[0], frame.shape[1], frame.shape[0], matrix, shapes)
            else:
                eye, head, quality = None, None, "One face must be visible"
            frame_time = time.monotonic()
            if frame_time - last_frame_at >= 0.1:
                camera_view = frame.copy()
                if len(face) == 1:
                    radius = max(1, frame.shape[1] // 640)
                    for landmark in face[0]:
                        cv2.circle(camera_view,
                                   (int(landmark.x * frame.shape[1]),
                                    int(landmark.y * frame.shape[0])),
                                   radius, (0, 255, 0), -1)
                encoded, jpeg = cv2.imencode(".jpg", camera_view, [cv2.IMWRITE_JPEG_QUALITY, 75])
                if encoded:
                    publish_frame(session_id, jpeg.tobytes())
                last_frame_at = frame_time
            with lock:
                last_processed = time.monotonic()
                state["quality"] = calibration.eye_status(eye) if eye is not None else quality
                state["face_status"] = calibration.face_status(eye)
                state["point"] = None
                if guided_capture is not None:
                    job = guided_capture
                    job["total"] += 1
                    if eye is not None:
                        job["frames"].append((eye, head))
                    if time.monotonic() >= job["until"]:
                        result = {"phase": job["phase"], "index": job["index"], "done": True}
                        try:
                            calibration.add(job["phase"], job["index"], job["frames"], job["total"])
                        except ValueError as exc:
                            result["error"] = str(exc)
                        state["guided_capture"] = result
                        guided_capture = None
                state["scan_signal"] = "uncertain"
                if f is not None and scan_model is not None:
                    state["scan_signal"] = switch.update(f[0], scan_model)
                else:
                    switch.reset()
                if capture is not None:
                    index, until, values = capture
                    if f is not None:
                        values.append(f)
                    if time.monotonic() >= until:
                        if len(values)>=8:
                            samples[index] = np.median(values,axis=0)
                            state["captured"] = index
                        else:
                            state["error"] = "Too few face frames. Check camera lighting and repeat this target."
                        capture = None
                        state["sampling"] = False
                if calibration.model is not None:
                    p = calibration.predict(eye, head) if eye is not None else None
                    if p is None:
                        if eye is not None and calibration.feature(eye) is not None:
                            state["quality"] = "Return to the calibrated head position"
                        smoothing.reset()
                    else:
                        state["point"] = smoothing.update(p)
                elif f is not None and coefficients is not None:
                    state["point"] = smoothing.update(f @ coefficients)
                else:
                    smoothing.reset()
                point_snapshot = list(state["point"]) if state.get("point") is not None else None
                quality_snapshot = state.get("quality", "Eye tracking unavailable")
            if frame_time - last_output_at >= 1.0:
                gaze_direction = _direction(point_snapshot)
                if point_snapshot is not None:
                    if previous_gaze is not None and np.linalg.norm(np.asarray(point_snapshot) - np.asarray(previous_gaze)) >= .08:
                        gaze_changes.append(frame_time)
                    previous_gaze = point_snapshot
                while gaze_changes and frame_time - gaze_changes[0] > 60:
                    gaze_changes.popleft()
                openings = eye.opening.tolist() if eye is not None else [None, None]
                try:
                    model_outputs.record(output_session_id, "eye_behaviour", {
                        "eye_detected": eye is not None,
                        "left_eye_openness": openings[0],
                        "right_eye_openness": openings[1],
                        "gaze_direction": gaze_direction,
                        "gaze_x": point_snapshot[0] if point_snapshot is not None else None,
                        "gaze_y": point_snapshot[1] if point_snapshot is not None else None,
                        "gaze_movement_frequency": len(gaze_changes),
                        "tracking_confidence": None,
                    }, patient_id=active_patient_id,
                       data_quality=quality_snapshot,
                       status="successful" if eye is not None and point_snapshot is not None else "unavailable",
                       duration=max(0.0, frame_time - last_output_at) if last_output_at else 1.0)
                except Exception as exc:
                    with lock:
                        state["output_store_error"] = str(exc)
                last_output_at = frame_time
            time.sleep(.015)
    except Exception as exc:
        with lock:
            state["error"] = str(exc)
    finally:
        if camera is not None: camera.release()
        if detector is not None: detector.close()
        end_session(session_id)
        if output_session_id:
            try:
                if state.get("error"):
                    model_outputs.record(output_session_id, "eye_behaviour", {
                        "eye_detected": False, "left_eye_openness": None,
                        "right_eye_openness": None, "gaze_direction": None,
                        "gaze_x": None, "gaze_y": None,
                        "gaze_movement_frequency": None, "tracking_confidence": None,
                    }, patient_id=active_patient_id, data_quality=str(state["error"]),
                       status="error", duration=0.0)
                model_outputs.end_session(output_session_id,
                                          status="error" if state.get("error") else "completed",
                                          metadata={"calibration_passed": bool(calibration and calibration.passed)})
            except Exception as exc:
                with lock:
                    state["output_store_error"] = str(exc)
        with lock:
            state.update(running=False, point=None, sampling=False)
            global active_session
            active_session = None

class CameraStart(BaseModel):
    patient_id: int = Field(gt=0)
    session_id: UUID


class CameraStop(BaseModel):
    session_id: UUID


@router.post("/camera/start")
def start(data: CameraStart):
    global worker, coefficients, capture, contact, scan_model, active_session, active_patient_id, calibration, guided_capture
    global output_session_id
    with closing(connect()) as db:
        if not db.execute("SELECT 1 FROM patients WHERE id=?", (data.patient_id,)).fetchone():
            raise HTTPException(404, "Patient not found.")
    with lock:
        if worker and worker.is_alive():
            if active_session == str(data.session_id):
                return {"started": True}
            raise HTTPException(409, "A camera session is already active.")
        try:
            new_output_session = model_outputs.start_session("eye_behaviour", data.patient_id,
                                                             source_session_id=data.session_id)
        except Exception as exc:
            raise HTTPException(503, "Could not create the eye-monitor database session.") from exc
        begin_session(data.patient_id, data.session_id)
        output_session_id = new_output_session
        active_session = str(data.session_id)
        active_patient_id = data.patient_id
        stop.clear()
        samples.clear()
        coefficients = capture = scan_model = guided_capture = None
        calibration, saved = load_saved_calibration(data.patient_id)
        contact = time.monotonic()
        state.update(running=True,point=None,error=None,captured=None,sampling=False,
                     quality="Waiting for face",
                     face_status={"label":"NO FACE","score":0.0,"movements":[]})
        worker = threading.Thread(target=loop, args=(data.session_id,), daemon=True)
        worker.start()
    return {"started": True, "calibration": saved}


@router.post("/camera/stop")
def shutdown(data: CameraStop):
    with lock:
        if active_session != str(data.session_id):
            return {"stopped": True}
        stop.set()
        current_worker = worker
    if current_worker:
        current_worker.join(timeout=5)
    return {"stopped": not current_worker or not current_worker.is_alive()}


@router.get("/camera/status")
def status(session_id: UUID):
    global contact
    with lock:
        if active_session != str(session_id):
            return {"running": False, "point": None, "error": "Camera session is no longer active."}
        contact = time.monotonic()
        result = dict(state)
        result["can_select"] = calibration.passed
        result["calibration_saved"] = calibration.passed
        age = time.monotonic() - last_processed
        result["frame_time_ms"] = last_processed * 1000 if age <= 0.75 else None
        if age > 0.75:
            result["point"] = None
            result["scan_signal"] = "uncertain"
        return result

class CalibrationRequest(BaseModel):
    session_id: UUID


class ValidateRequest(CalibrationRequest):
    width: int = Field(default=1280, ge=1, le=8192)
    height: int = Field(default=720, ge=1, le=8192)


class GuidedTarget(CalibrationRequest):
    phase: Literal["train", "validate"]
    index: int = Field(ge=0)


def require_active(session_id):
    if not state["running"] or active_session != str(session_id):
        raise HTTPException(409, "Camera session is no longer active.")


@router.post("/camera/calibration/reset")
def reset_calibration(data: CalibrationRequest):
    global calibration, guided_capture, coefficients, capture
    with lock:
        require_active(data.session_id)
        calibration = Calibration()
        guided_capture = coefficients = capture = None
        state.update(point=None, guided_capture=None, sampling=False)
    return {"reset": True}


@router.post("/camera/calibration/capture")
def guided_target(data: GuidedTarget):
    global guided_capture
    with lock:
        require_active(data.session_id)
        limit = len(TRAIN_TARGETS) if data.phase == "train" else len(VALIDATION_TARGETS)
        if data.index >= limit or guided_capture is not None or capture is not None:
            raise HTTPException(400, "Target invalid or capture already running.")
        if data.phase == "validate" and calibration.model is None:
            raise HTTPException(400, "Fit all training targets first.")
        guided_capture = {"phase": data.phase, "index": data.index, "until": time.monotonic() + 1.5,
                          "frames": [], "total": 0}
        state["guided_capture"] = {"phase": data.phase, "index": data.index, "done": False}
    return {"capturing": True}


@router.post("/camera/calibration/fit")
def fit_calibration(data: CalibrationRequest):
    with lock:
        require_active(data.session_id)
        if guided_capture is not None:
            raise HTTPException(409, "Wait for capture to finish.")
        try:
            return calibration.fit()
        except ValueError as exc:
            raise HTTPException(400, str(exc)) from exc


@router.post("/camera/calibration/validate")
def validate_calibration(data: ValidateRequest):
    with lock:
        require_active(data.session_id)
        if guided_capture is not None:
            raise HTTPException(409, "Wait for capture to finish.")
        try:
            result = calibration.validate(data.width, data.height)
            if result.get("passed") and active_patient_id is not None:
                save_calibration(active_patient_id, calibration, data.width, data.height)
                result["saved"] = True
            return result
        except ValueError as exc:
            raise HTTPException(400, str(exc)) from exc


@router.post("/camera/calibration/delete")
def delete_calibration(data: CalibrationRequest):
    global calibration, guided_capture, coefficients, capture, scan_model
    with lock:
        require_active(data.session_id)
        if active_patient_id is None:
            raise HTTPException(409, "Patient session is unavailable.")
        delete_saved_calibration(active_patient_id)
        calibration = Calibration()
        guided_capture = coefficients = capture = scan_model = None
        state.update(point=None, guided_capture=None, sampling=False, scan_signal="uncertain")
    return {"deleted": True}


class Target(BaseModel):
    index: int

@router.post("/camera/sample")
def sample(t: Target):
    global capture, coefficients, scan_model, calibration, guided_capture
    with lock:
        if not state["running"] or capture is not None or not 0<=t.index<5:
            raise HTTPException(400, "Camera busy or target invalid")
        coefficients = scan_model = None
        if t.index == 0:
            samples.clear()
            calibration = Calibration()
            guided_capture = None
        state.update(captured=None,error=None,sampling=True)
        capture = (t.index,time.monotonic()+3,[])
    return {"sampling": True}

@router.post("/camera/calibrate")
def calibrate():
    global coefficients
    with lock:
        if capture is not None or len(samples)!=5:
            raise HTTPException(400, "Capture all targets first")
        x = np.array([samples[i] for i in range(5)])
        y = np.array(targets)
        try:
            coefficients = fit_gaze(x, y)
        except ValueError as exc:
            raise HTTPException(400, str(exc)) from exc
    return {"calibrated": True}

@router.post("/camera/calibrate-switch")
def calibrate_switch():
    global scan_model
    with lock:
        if capture is not None or not all(i in samples for i in range(4)):
            raise HTTPException(400, "Capture all four switch targets first.")
        try:
            scan_model = fit_switch(samples)
        except ValueError as exc:
            raise HTTPException(400, str(exc)) from exc
    return {"calibrated": True}
