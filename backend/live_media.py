"""Local live-media relay for the CareBridge development workspace.

Frames and signaling are held in memory only. This is not a hospital deployment.
"""
from threading import Lock
from time import monotonic, sleep
from uuid import UUID

from fastapi import APIRouter, HTTPException
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field
import noise_alerts
from typing import Literal

router = APIRouter(prefix="/care/live", tags=["Live patient media"])
_lock = Lock()
_session = None


def begin_session(patient_id, session_id):
    global _session
    with _lock:
        if _session is not None:
            raise HTTPException(409, "A camera session is already active.")
        _session = {"patient_id": patient_id, "id": str(session_id), "frame": None,
                    "frame_number": 0, "frame_at": 0.0, "noise": noise_alerts.NoiseMonitor(), "microphone_enabled": False, "offer": None, "answer": None, "peer_id": None}


def end_session(session_id):
    global _session
    with _lock:
        if _session and _session["id"] == str(session_id):
            _session = None


def publish_frame(session_id, jpeg):
    with _lock:
        if _session and _session["id"] == str(session_id):
            _session["frame"] = jpeg
            _session["frame_number"] += 1
            _session["frame_at"] = monotonic()


def require_session(session_id):
    # Caller holds _lock.
    if not _session or _session["id"] != str(session_id):
        raise HTTPException(404, "Live session is no longer available.")
    return _session


@router.get("/patients/{patient_id}/status")
def session_status(patient_id: int):
    with _lock:
        if not _session or _session["patient_id"] != patient_id:
            return {"active": False}
        return {"active": True, "session_id": _session["id"], "microphone_enabled": _session["microphone_enabled"],
                "has_frame": _session["frame"] is not None and monotonic() - _session["frame_at"] < 2,
                "noise": _session["noise"].status(monotonic())}


@router.get("/sessions/{session_id}/video")
def video(session_id: UUID):
    key = str(session_id)
    with _lock:
        require_session(key)

    def frames():
        last = -1
        while True:
            with _lock:
                if not _session or _session["id"] != key:
                    return
                frame, number = _session["frame"], _session["frame_number"]
            if frame is not None and number != last:
                last = number
                yield b"--frame\r\nContent-Type: image/jpeg\r\n\r\n" + frame + b"\r\n"
            sleep(0.06)

    return StreamingResponse(frames(), media_type="multipart/x-mixed-replace; boundary=frame",
                             headers={"Cache-Control": "no-store"})


class MicrophoneState(BaseModel):
    enabled: bool


@router.post("/sessions/{session_id}/microphone")
def microphone(session_id: UUID, data: MicrophoneState):
    with _lock:
        session = require_session(session_id)
        session["microphone_enabled"] = data.enabled
        if not data.enabled:
            session["noise"].reset()
            session.update(peer_id=None, offer=None, answer=None)
    return {"enabled": data.enabled}


class LevelSample(BaseModel):
    dbfs: float = Field(ge=-100, le=0, allow_inf_nan=False)


class NoiseThreshold(BaseModel):
    dbfs: float = Field(ge=-45, le=-6, allow_inf_nan=False)


@router.post("/sessions/{session_id}/levels")
def level_sample(session_id: UUID, data: LevelSample):
    with _lock:
        session = require_session(session_id)
        if not session["microphone_enabled"]:
            raise HTTPException(409, "Microphone is not enabled.")
        monitor = session["noise"]
        event = monitor.update(data.dbfs, monotonic())
        if event:
            noise_alerts.record(session["patient_id"], session_id, event)
            monitor.saved()
        return monitor.status(monotonic())


@router.post("/sessions/{session_id}/noise-threshold")
def set_noise_threshold(session_id: UUID, data: NoiseThreshold):
    with _lock:
        session = require_session(session_id)
        session["noise"] = noise_alerts.NoiseMonitor(data.dbfs)
        return session["noise"].status(monotonic())


class Description(BaseModel):
    type: Literal["offer", "answer"]
    sdp: str


class Signal(BaseModel):
    peer_id: UUID
    description: Description


class Peer(BaseModel):
    peer_id: UUID


@router.post("/sessions/{session_id}/offer")
def offer(session_id: UUID, data: Signal):
    if data.description.type != "offer":
        raise HTTPException(400, "Expected an offer.")
    with _lock:
        session = require_session(session_id)
        if not session["microphone_enabled"]:
            raise HTTPException(409, "Enable the patient microphone first.")
        session.update(peer_id=str(data.peer_id), offer=data.description.model_dump(), answer=None)
    return {"accepted": True}


@router.get("/sessions/{session_id}/offer")
def get_offer(session_id: UUID):
    with _lock:
        session = require_session(session_id)
        return {"peer_id": session["peer_id"], "description": session["offer"]}


@router.post("/sessions/{session_id}/answer")
def answer(session_id: UUID, data: Signal):
    if data.description.type != "answer":
        raise HTTPException(400, "Expected an answer.")
    with _lock:
        session = require_session(session_id)
        if session["peer_id"] != str(data.peer_id):
            raise HTTPException(409, "The listening session changed.")
        session["answer"] = data.description.model_dump()
    return {"accepted": True}


@router.get("/sessions/{session_id}/answer")
def get_answer(session_id: UUID):
    with _lock:
        session = require_session(session_id)
        return {"peer_id": session["peer_id"], "description": session["answer"]}


@router.post("/sessions/{session_id}/disconnect")
def disconnect(session_id: UUID, data: Peer):
    with _lock:
        session = require_session(session_id)
        if session["peer_id"] == str(data.peer_id):
            session.update(peer_id=None, offer=None, answer=None)
    return {"disconnected": True}
