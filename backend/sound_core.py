"""Name human sounds from a microphone and ignore everything else (YAMNet, on this computer)."""
import zipfile
from collections import deque
from pathlib import Path

import numpy as np
from mediapipe.tasks import python as mp_python
from mediapipe.tasks.python import audio
from mediapipe.tasks.python.components import containers

MODEL_PATH = Path(__file__).with_name("sound_model") / "yamnet.tflite"
SAMPLE_RATE = 16000
WINDOW = 15600                     # 0.975 s, the length the model expects
HOP = SAMPLE_RATE // 4             # classify four times a second

# What the nurse reads: (alert level or None, the model's own class names)
SOUNDS = {
    "SCREAMING": ("CHECK NOW", ("Screaming",)),
    "SHOUTING": ("CHECK NOW", ("Shout", "Yell", "Bellow", "Children shouting")),
    "GASPING OR WHEEZING": ("CHECK SOON", ("Gasp", "Wheeze")),
    "CRYING": ("CHECK SOON", ("Crying, sobbing", "Baby cry, infant cry", "Whimper")),
    "MOANING OR GROANING": ("CHECK SOON", ("Wail, moan", "Groan", "Grunt")),
    "PANTING": ("CHECK SOON", ("Pant",)),
    "COUGHING": (None, ("Cough", "Throat clearing")),
    "SNEEZING": (None, ("Sneeze",)),
    "SNORING": (None, ("Snoring",)),
    "LAUGHING": (None, ("Laughter", "Baby laughter", "Giggle", "Belly laugh", "Chuckle, chortle")),
    "SIGHING": (None, ("Sigh",)),
    "HICCUP OR BURP": (None, ("Hiccup", "Burping, eructation")),
    "TALKING": (None, ("Speech", "Child speech, kid speaking", "Conversation",
                       "Narration, monologue", "Babbling", "Whispering")),
}
# These describe the room, not a source, so they do not count against a human sound
ROOM_WORDS = ("Silence", "Inside,", "Outside,", "Reverberation", "Echo", "Field recording")

# Tuned on real recordings (see evaluate_sounds.py)
MIN_SCORE = 0.3                    # how sure the model must be for an everyday sound,
MIN_DISTRESS_SCORE = 0.2           # for a sound that can raise an alert (missing it is worse)
# and in both cases it must beat every non-human explanation
MIN_RMS = 0.004                    # about -48 dBFS: quieter than this is never classified
FLOOR_FACTOR = 2.0                 # a sound must be twice the room's background level
# To alert, a sound must be heard in this many windows, or once with this much certainty
ALERT_RULE = {"SCREAMING": (1, 0.3), "SHOUTING": (1, 0.3),
              "MOANING OR GROANING": (1, 0.3)}   # pain sounds: missing one is the worse mistake
DEFAULT_ALERT_RULE = (2, 0.6)
# One cough, yawn or sigh can sound like trouble, so these alert only when they keep coming
REPEATED = {"COUGHING": "REPEATED COUGHING", "GASPING OR WHEEZING": "REPEATED GASPING OR WHEEZING"}
REPEATS, REPEAT_SECONDS = 3, 60.0
LONG_GASPING_SECONDS = 4.0         # or when gasping or wheezing goes on without a break
MERGE_SECONDS = 1.5                # the same sound within this gap is one event
ALERT_QUIET_SECONDS = 60.0


class Classifier:
    def __init__(self, model_path=MODEL_PATH):
        if not Path(model_path).exists():
            raise FileNotFoundError(f"Sound model missing: {model_path}")
        data = Path(model_path).read_bytes()
        with zipfile.ZipFile(model_path) as bundle:
            self.labels = bundle.read("yamnet_label_list.txt").decode().splitlines()
        options = audio.AudioClassifierOptions(
            base_options=mp_python.BaseOptions(model_asset_buffer=data))
        self.model = audio.AudioClassifier.create_from_options(options)
        index = {name: i for i, name in enumerate(self.labels)}
        self.groups = {kind: [index[name] for name in names] for kind, (_, names) in SOUNDS.items()}
        human = {i for ids in self.groups.values() for i in ids}
        self.other = [i for i, name in enumerate(self.labels)
                      if i not in human and not name.startswith(ROOM_WORDS)
                      and name != "Breathing"]

    def scores(self, window):
        clip = containers.AudioData.create_from_array(window.astype(np.float32), SAMPLE_RATE)
        categories = self.model.classify(clip)[0].classifications[0].categories
        result = np.zeros(len(self.labels))
        for category in categories:
            result[category.index] = category.score
        return result

    def human_sound(self, window):
        """(name, score) of the human sound in one window, or None for anything else."""
        scores = self.scores(window)
        outside = float(scores[self.other].max())

        def best(distress):
            kinds = [k for k in SOUNDS if bool(SOUNDS[k][0]) is distress]
            kind = max(kinds, key=lambda k: scores[self.groups[k]].max())
            return kind, float(scores[self.groups[kind]].max())

        # A distress sound wins over talking: moans are otherwise often heard as speech
        kind, score = best(True)
        if score < MIN_DISTRESS_SCORE or score < outside:
            kind, score = best(False)
            if score < MIN_SCORE or score < outside:
                return None
        return kind, score

    def close(self):
        self.model.close()


class SoundEvents:
    """Turns a stream of audio into events, ignoring quiet and non-human sounds."""

    def __init__(self, classifier, on_event=None, on_alert=None):
        self.classifier = classifier
        self.on_event, self.on_alert = on_event, on_alert
        self.buffer = np.zeros(0, np.float32)    # the last 12 seconds
        self.start = 0                           # sample number of buffer[0]
        self.done = 0                            # samples already classified
        self.levels = deque(maxlen=120)          # loudness of the last 30 seconds
        self.level = 0.0
        self.open = None                         # the event still being heard
        self.repeats = {kind: deque() for kind in REPEATED}
        self.quiet_until = {}

    def seconds(self, sample):
        return sample / SAMPLE_RATE

    def push(self, samples):
        self.buffer = np.concatenate([self.buffer, samples.astype(np.float32).ravel()])
        end = self.start + len(self.buffer)
        while end - self.done >= HOP and end >= WINDOW:
            self.done = max(self.done + HOP, WINDOW)
            self._window(self.done)
        extra = len(self.buffer) - 12 * SAMPLE_RATE
        if extra > 0:
            self.buffer, self.start = self.buffer[extra:], self.start + extra

    def _window(self, end):
        window = self.buffer[end - WINDOW - self.start:end - self.start]
        self.level = float(np.sqrt(np.mean(window[-HOP:] ** 2)))
        floor = float(np.percentile(self.levels, 20)) if len(self.levels) >= 4 else 0.0
        self.levels.append(self.level)
        loudness = float(np.sqrt(np.mean(window ** 2)))
        found = None
        if loudness >= max(MIN_RMS, FLOOR_FACTOR * floor):
            found = self.classifier.human_sound(window)
        now = self.seconds(end)
        if self.open and (found is None or found[0] != self.open["type"]):
            if now - self.open["last"] > MERGE_SECONDS or found is not None:
                self.close()
        if found is None:
            return
        kind, score = found
        if not self.open:
            self.open = {"type": kind, "score": score, "first": now, "last": now,
                         "level": None, "windows": 0, "alerted": False}
        self.open["last"] = now
        self.open["score"] = max(self.open["score"], score)
        self.open["windows"] += 1
        if kind in REPEATED:
            long_gasping = (kind == "GASPING OR WHEEZING"
                            and now - self.open["first"] >= LONG_GASPING_SECONDS)
            if self.open["windows"] == 1:
                recent = self.repeats[kind]
                recent.append(now)
                while now - recent[0] > REPEAT_SECONDS:
                    recent.popleft()
                if len(recent) >= REPEATS:
                    self._alert(now, "CHECK SOON", REPEATED[kind])
            if long_gasping and not self.open["alerted"]:
                self._alert(now, "CHECK SOON", "LONG GASPING OR WHEEZING")
            return
        windows, strong = ALERT_RULE.get(kind, DEFAULT_ALERT_RULE)
        sure = self.open["windows"] >= windows or score >= strong
        if SOUNDS[kind][0] and sure and not self.open["alerted"]:
            self._alert(now, SOUNDS[kind][0], kind)

    def _alert(self, now, level, reason):
        self.open["alerted"] = True
        self.open["level"] = level
        if now >= self.quiet_until.get(reason, 0):  # do not repeat the same alert at once
            self.quiet_until[reason] = now + ALERT_QUIET_SECONDS
            if self.on_alert:
                self.on_alert(level, reason)

    def close(self):
        """Finish the open event and hand over its audio."""
        if not self.open:
            return
        event, self.open = self.open, None
        first = int((event["first"] - WINDOW / SAMPLE_RATE) * SAMPLE_RATE) - self.start
        last = int((event["last"] + 0.25) * SAMPLE_RATE) - self.start
        clip = self.buffer[max(first, 0):max(last, 0)].copy()
        if self.on_event:
            self.on_event(event, clip)
