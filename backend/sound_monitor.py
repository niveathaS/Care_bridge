"""Microphone for the bedside face monitor: names human sounds, ignores other noise.

Face detection is not touched. Audio is processed on this computer. A short clip of a
human sound is saved only when the operator confirms consent; nothing else is kept.
"""
import csv
import math
import queue
import re
import threading
import time
import wave
from collections import Counter, deque
from datetime import datetime
from pathlib import Path
from uuid import uuid4

import numpy as np
from fastapi import APIRouter, HTTPException
from fastapi.responses import FileResponse
from pydantic import BaseModel, Field

import model_outputs
import sound_core as sc
from face_monitor_api import store_nurse_alert

router = APIRouter(prefix="/care/sound-monitor", tags=["Sound monitor"])
REPORTS = Path(__file__).with_name("sound_reports")
NO_AUDIO_SECONDS = 5.0
CLIP_NAME = re.compile(r"^\d{3}_[A-Z_]+\.wav$")

lock = threading.Lock()
listener = None


class Listener:
    """Reads the microphone on a background thread until told to stop."""

    def __init__(self, patient, patient_id, save_clips):
        self.patient, self.patient_id, self.save_clips = patient, patient_id, save_clips
        safe = re.sub(r"[^A-Za-z0-9_-]", "_", patient)
        stamp = datetime.now().strftime("%Y-%m-%d_%H%M%S")
        REPORTS.mkdir(exist_ok=True)
        (REPORTS / ".gitignore").write_text("*\n")  # patient audio must never be committed
        self.folder = REPORTS / f"{safe}_{stamp}"
        self.folder.mkdir(exist_ok=True)
        self.blocks = queue.Queue(maxsize=400)
        self.stopping = threading.Event()
        self.events, self.counts, self.alerts = deque(maxlen=20), Counter(), []
        self.level, self.hearing, self.error, self.alert = 0.0, None, None, None
        self.alert_at = 0.0
        self.saved_to_record = True
        self.session = None
        self.number = 0
        self.started = time.monotonic()
        self.thread = threading.Thread(target=self._run, daemon=True)

    def _audio(self, data, frames, when, status):  # called by the sound card: copy and leave
        try:
            self.blocks.put_nowait(data[:, 0].copy())
        except queue.Full:
            pass

    def _run(self):
        try:
            import sounddevice

            self.session = model_outputs.start_session(
                "voice_audio", self.patient_id, self.patient,
                metadata={"classifier": "YAMNet", "clips_need_consent": True})
            classifier = sc.Classifier()
            events = sc.SoundEvents(classifier, on_event=self._event, on_alert=self._alert)
            with sounddevice.InputStream(samplerate=sc.SAMPLE_RATE, channels=1, dtype="float32",
                                         blocksize=sc.HOP, callback=self._audio):
                last_audio = time.monotonic()
                while not self.stopping.is_set():
                    try:
                        block = self.blocks.get(timeout=0.2)
                    except queue.Empty:
                        if time.monotonic() - last_audio > NO_AUDIO_SECONDS:
                            raise RuntimeError("no audio is arriving from the microphone")
                        continue
                    last_audio = time.monotonic()
                    events.push(block)
                    self.level = events.level
                    self.hearing = events.open["type"] if events.open else None
            events.close()
            classifier.close()
        except Exception as problem:  # never stop listening silently
            self.error = f"The microphone stopped: {problem}"
            self._alert("CHECK SOON", "MICROPHONE NOT LISTENING")

    def _alert(self, level, reason):
        alert = {"level": level, "reason": f"SOUND: {reason}", "time": datetime.now().strftime("%H:%M:%S")}
        # An urgent banner is not replaced by a lesser one for two minutes
        if (not self.alert or level == "CHECK NOW" or self.alert["level"] != "CHECK NOW"
                or time.monotonic() - self.alert_at > 120):
            self.alert, self.alert_at = alert, time.monotonic()
        self.alerts.append(alert)
        try:  # the same list and beep the nurse already uses for face alerts
            store_nurse_alert(uuid4().hex, self.patient_id, self.patient, alert)
        except Exception:
            self.saved_to_record = False

    def _event(self, event, audio):
        self.number += 1
        clip = None
        if self.save_clips and len(audio):
            clip = f"{self.number:03d}_{event['type'].replace(' ', '_')}.wav"
            with wave.open(str(self.folder / clip), "wb") as out:
                out.setnchannels(1)
                out.setsampwidth(2)
                out.setframerate(sc.SAMPLE_RATE)
                out.writeframes((np.clip(audio, -1, 1) * 32767).astype(np.int16).tobytes())
        loudness = float(np.sqrt(np.mean(audio ** 2))) if len(audio) else 0.0
        record = {"id": self.number, "time": datetime.now().strftime("%H:%M:%S"),
                  "type": event["type"], "level": event["level"],
                  "match": round(event["score"], 2), "clip": clip}
        self.events.appendleft(record)
        self.counts[event["type"]] += 1
        new = not (self.folder / "sounds.csv").exists()
        with open(self.folder / "sounds.csv", "a", newline="", encoding="utf-8") as out:
            writer = csv.DictWriter(out, fieldnames=list(record))
            if new:
                writer.writeheader()
            writer.writerow(record)
        try:
            model_outputs.record(self.session, "voice_audio", {
                "audio_available": True,
                "sound_type": event["type"],
                "sound_intensity": round(20 * math.log10(loudness + 1e-6), 1),
                "voice_activity_detected": event["type"] == "TALKING",
                "vocalisation_duration": round(event["last"] - event["first"] + 0.5, 1),
                "audio_quality": "not assessed"},
                patient_id=self.patient_id, patient_code=self.patient)
        except Exception:
            self.saved_to_record = False

    def summary(self):
        minutes, seconds = divmod(int(time.monotonic() - self.started), 60)
        lines = ["PATIENT SOUNDS - SESSION SUMMARY (prototype, not validated)",
                 f"Patient: {self.patient}    Listened: {minutes} min {seconds:02d} s",
                 "", "Detected sound events:"]
        for kind in sc.SOUNDS:
            lines.append(f"  {kind:<24} {self.counts.get(kind, 0)}")
        lines += ["", f"Total detected events: {sum(self.counts.values())}",
                  f"Alerts issued: {len(self.alerts)}"]
        lines += [f"  {a['time']}  {a['level']:<10}  {a['reason']}" for a in self.alerts]
        if not self.counts:
            lines.append("No human sound events were classified.")
        lines += ["", "Clip saving at session end: " + ("enabled" if self.save_clips else "disabled"),
                  "Clip saving follows the consent setting at each event."]
        if self.error:
            lines.append("Microphone status: " + self.error)
        if not self.saved_to_record:
            lines.append("Warning: some records or alerts could not be saved.")
        lines += ["", "Labels are estimates and may include visitors or devices.",
                  "Silence does not establish wellbeing. Check the patient directly."]
        return "\n".join(lines)


    def stop(self):
        self.stopping.set()
        self.thread.join(timeout=5)
        text = self.summary()
        (self.folder / "summary.txt").write_text(text + "\n", encoding="utf-8")
        if self.session:
            model_outputs.end_session(self.session, summary=text)
        return text


class StartRequest(BaseModel):
    patient: str = Field(default="TEST-01", min_length=1, max_length=32)
    patient_id: int | None = Field(default=None, gt=0)
    save_clips: bool = False


class Consent(BaseModel):
    save_clips: bool


@router.post("/start")
def start(data: StartRequest):
    global listener
    if not sc.MODEL_PATH.exists():
        raise HTTPException(503, "The sound model is missing: backend/sound_model/yamnet.tflite")
    with lock:
        if listener and listener.thread.is_alive():
            raise HTTPException(409, "The microphone is already listening.")
        listener = Listener(data.patient, data.patient_id, data.save_clips)
        listener.thread.start()
    return {"listening": True}


@router.post("/stop")
def stop():
    global listener
    with lock:
        if not listener or listener.stopping.is_set():
            return {"listening": False, "summary": ""}
        return {"listening": False, "summary": listener.stop()}


@router.post("/consent")
def consent(data: Consent):
    if listener:
        listener.save_clips = data.save_clips
    return {"save_clips": data.save_clips}


@router.get("/status")
def status():
    current = listener
    if not current:
        return {"listening": False, "events": [], "level": 0, "error": None}
    return {"listening": current.thread.is_alive() and not current.stopping.is_set(),
            "level": current.level, "hearing": current.hearing, "events": list(current.events),
            "alert": current.alert, "error": current.error, "saving_clips": current.save_clips,
            "saved_to_record": current.saved_to_record, "counts": dict(current.counts), "categories": list(sc.SOUNDS), "alert_rules": {kind: ("CHECK SOON on repetition" if kind in sc.REPEATED else rule[0] or "Listed only") for kind, rule in sc.SOUNDS.items()}, "alert_count": len(current.alerts)}


@router.get("/clips/{name}")
def clip(name: str):
    if not listener or not CLIP_NAME.match(name) or not (listener.folder / name).is_file():
        raise HTTPException(404, "No such clip.")
    return FileResponse(listener.folder / name, media_type="audio/wav")


