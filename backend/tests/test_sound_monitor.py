"""Sound monitor tests with a simulated microphone and classifier. No hardware needed."""
import sys
import tempfile
import threading
import time
import types
import unittest
from contextlib import closing
from pathlib import Path
from unittest.mock import patch

import numpy as np
from fastapi import HTTPException

import care_workflow
import face_monitor_api
import model_outputs
import sound_core as sc
import sound_monitor

# In these tests the loudness of a tone says which "sound" it is
SCREAM, COUGH, TALK, GASP, OUTSIDE_NOISE = 0.5, 0.4, 0.3, 0.2, 0.1


class FakeClassifier:
    def human_sound(self, window):
        loudest = float(np.abs(window[-4000:]).max())
        for amplitude, name in ((SCREAM, "SCREAMING"), (COUGH, "COUGHING"), (TALK, "TALKING"),
                                (GASP, "GASPING OR WHEEZING")):
            if loudest > amplitude - 0.05:
                return name, 0.9
        return None  # loud, but not a human sound

    def close(self):
        pass


def sound(*parts):
    """Build audio from (seconds, amplitude) parts."""
    pieces = []
    for seconds, amplitude in parts:
        t = np.arange(int(seconds * sc.SAMPLE_RATE)) / sc.SAMPLE_RATE
        pieces.append((amplitude * np.sin(2 * np.pi * 440 * t)).astype(np.float32))
    return np.concatenate(pieces)


def listen(audio):
    events, alerts = [], []
    tracker = sc.SoundEvents(FakeClassifier(), on_event=lambda e, clip: events.append(e["type"]),
                             on_alert=lambda level, reason: alerts.append((level, reason)))
    for start in range(0, len(audio), 1600):
        tracker.push(audio[start:start + 1600])
    tracker.close()
    return events, alerts


class SoundRuleTests(unittest.TestCase):
    def test_outside_noise_and_silence_are_ignored(self):
        self.assertEqual(listen(sound((2, 0), (5, OUTSIDE_NOISE), (2, 0))), ([], []))

    def test_scream_alerts_at_once_and_talking_never(self):
        self.assertEqual(listen(sound((2, 0), (1, SCREAM), (3, 0))),
                         (["SCREAMING"], [("CHECK NOW", "SCREAMING")]))
        self.assertEqual(listen(sound((2, 0), (4, TALK), (3, 0))), (["TALKING"], []))

    def test_coughs_alert_only_when_repeated(self):
        events, alerts = listen(sound((2, 0), *[(0.5, COUGH), (3, 0)] * 3))
        self.assertEqual(events, ["COUGHING"] * 3)
        self.assertEqual(alerts, [("CHECK SOON", "REPEATED COUGHING")])

    def test_one_gasp_is_quiet_but_long_gasping_alerts(self):
        self.assertEqual(listen(sound((2, 0), (1, GASP), (3, 0)))[1], [])
        self.assertEqual(listen(sound((2, 0), (7, GASP), (3, 0)))[1],
                         [("CHECK SOON", "LONG GASPING OR WHEEZING")])


@unittest.skipUnless(sc.MODEL_PATH.exists(), "sound model not downloaded")
class RealModelTests(unittest.TestCase):
    def test_model_ignores_silence_and_hiss(self):
        classifier = sc.Classifier()
        hiss = (0.05 * np.random.default_rng(0).standard_normal(sc.WINDOW)).astype(np.float32)
        self.assertIsNone(classifier.human_sound(np.zeros(sc.WINDOW, np.float32)))
        self.assertIsNone(classifier.human_sound(hiss))
        classifier.close()


class FakeStream:
    """Plays prepared audio into the callback, faster than real time."""
    audio = sound((2, 0), (1, SCREAM), (3, 0))

    def __init__(self, callback, blocksize, **options):
        self.callback, self.blocksize, self.done = callback, blocksize, threading.Event()

    def __enter__(self):
        def play():
            for start in range(0, len(self.audio), self.blocksize):
                self.callback(self.audio[start:start + self.blocksize, None], 0, None, None)
                time.sleep(0.005)
            while not self.done.is_set():
                self.callback(np.zeros((self.blocksize, 1), np.float32), 0, None, None)
                time.sleep(0.05)
        threading.Thread(target=play, daemon=True).start()
        return self

    def __exit__(self, *error):
        self.done.set()


class SoundServiceTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        folder = Path(temp.name)
        for patcher in (patch.object(care_workflow, "DB", folder / "care.db"),
                        patch.object(model_outputs, "DB", folder / "care.db"),
                        patch.object(sound_monitor, "REPORTS", folder / "sounds"),
                        patch.object(sound_monitor, "listener", None),
                        patch.object(sc, "Classifier", FakeClassifier),
                        patch.dict(sys.modules, {"sounddevice": types.SimpleNamespace(InputStream=FakeStream)})):
            patcher.start()
            self.addCleanup(patcher.stop)
        with closing(care_workflow.connect()):
            pass

    def hear(self, save_clips):
        sound_monitor.start(sound_monitor.StartRequest(patient="BED 1", patient_id=1, save_clips=save_clips))
        for _ in range(100):
            status = sound_monitor.status()
            if status["events"]:
                return status
            time.sleep(0.05)
        self.fail(f"nothing was heard: {status}")

    def test_scream_reaches_the_nurse_and_the_patient_record(self):
        status = self.hear(save_clips=False)
        self.assertEqual(status["events"][0]["type"], "SCREAMING")
        self.assertIsNone(status["events"][0]["clip"])  # no consent, no audio kept
        self.assertFalse(list(sound_monitor.listener.folder.glob("*.wav")))
        alerts = face_monitor_api.list_nurse_alerts()
        self.assertEqual([(a["level"], a["reason"]) for a in alerts], [("CHECK NOW", "SOUND: SCREAMING")])
        with closing(model_outputs._db()) as db:
            row = db.execute("SELECT model_name, features FROM model_observations").fetchone()
        self.assertEqual(row["model_name"], "voice_audio")
        self.assertIn('"sound_type":"SCREAMING"', row["features"])
        self.assertIn("SCREAMING", sound_monitor.stop()["summary"])
        self.assertFalse(sound_monitor.status()["listening"])

    def test_clip_is_saved_with_consent_and_paths_are_checked(self):
        clip = self.hear(save_clips=True)["events"][0]["clip"]
        self.assertEqual(Path(sound_monitor.clip(clip).path).read_bytes()[:4], b"RIFF")
        for bad in ("../../care.db", "..\\..\\main.py", "sounds.csv", "999_NOPE.wav"):
            with self.assertRaises(HTTPException, msg=bad):
                sound_monitor.clip(bad)
        self.assertEqual((sound_monitor.REPORTS / ".gitignore").read_text(), "*\n")
        sound_monitor.stop()


if __name__ == "__main__":
    unittest.main()
