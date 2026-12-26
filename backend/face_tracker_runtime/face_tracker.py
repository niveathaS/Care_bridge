"""Bedside face monitor: green dots, a face score, alerts for the nurse and a session report.

    python face_tracker.py --patient BED-12              monitor
    python face_tracker.py --patient BED-12 --validate   compare with a nurse's own scores

Keys: A answer an alert | 0 1 2 nurse's own face score | R new relaxed face | Q end and save

Face score: 0 relaxed, 1 tense, 2 grimacing. The words follow the face item of the CPOT
pain scale, but this is NOT a CPOT assessment and nothing here is clinically validated.
Student prototype, not a medical device: never use it in place of checks or the call button.
No video or images are saved. Reports hold a bed number, times and states.
"""
import argparse
import csv
import re
import sys
import threading
import time
from collections import Counter
from pathlib import Path

import cv2
import numpy as np

import eye_tracker as et

REPORT_FOLDER = Path(__file__).with_name("reports")
SCORE_WORDS = {0: "RELAXED", 1: "TENSE", 2: "GRIMACING", None: "NOT VISIBLE"}
METER_LABELS = ("CALM", "PAIN", "SCARED / SURPRISED", "ANGRY", "SAD", "HAPPY", "RESTING", "NO FACE")
SCORE_COLOURS = {0: (0, 200, 0), 1: (0, 165, 255), 2: (0, 0, 255), None: (150, 150, 150)}
FEELING_COLOURS = {"PAIN": (0, 0, 255), "SCARED / SURPRISED": (0, 165, 255),
                   "ANGRY": (0, 100, 255), "SAD": (255, 160, 60), "HAPPY": (0, 200, 0),
                   "CALM": (255, 255, 255), "RESTING": (180, 180, 180), "NO FACE": (180, 180, 180)}

# Alert rules are starting values. Ward staff should decide them.
RULES = {  # reason: (level, seconds it must last)
    "GRIMACING": ("CHECK NOW", 3.0),
    "PAIN >70%": ("CHECK NOW", 5.0),
    "PAIN >=50%": ("CHECK NOW", 11.0),
    "PAIN >=30%": ("CHECK NOW", 18.0),
    "TENSE OR DISTRESSED": ("CHECK SOON", 30.0),
    "UNUSUAL MOVEMENT": ("CHECK SOON", 10.0),
    "FACE NOT VISIBLE": ("CHECK SOON", 30.0),
}
URGENCY = {"CHECK SOON": 1, "CHECK NOW": 2}
QUIET_SECONDS = 60.0  # after a nurse answers, the same alert waits this long


class Alerts:
    """Starts an alert when a condition lasts long enough. It stays until a nurse answers."""

    def __init__(self):
        self.since, self.quiet_until, self.active = {}, {}, None

    def update(self, monitor, now):
        """Return the alert if a new one starts now, otherwise None."""
        visible = monitor.state != "NO FACE"
        score = monitor.face_score or 0
        pain_strength = getattr(monitor, "strengths", {}).get("PAIN", 0.0)
        true_now = {
            "GRIMACING": visible and score == 2,
            "PAIN >70%": visible and pain_strength > .70,
            "PAIN >=50%": visible and pain_strength >= .50,
            "PAIN >=30%": visible and pain_strength >= .30,
            "TENSE OR DISTRESSED": visible and (
                score >= 1 or monitor.feeling == "SCARED / SURPRISED"),
            "UNUSUAL MOVEMENT": visible and score < 2 and monitor.state == "UNUSUAL",
            "FACE NOT VISIBLE": not visible,
        }
        started = None
        for reason, (level, needed) in RULES.items():
            if not true_now[reason]:
                self.since.pop(reason, None)
                continue
            lasted = now - self.since.setdefault(reason, now)
            if lasted < needed or now < self.quiet_until.get(reason, 0):
                continue
            if self.active is None or URGENCY[level] > URGENCY[self.active["level"]]:
                self.active = started = {"level": level, "reason": reason, "at": now}
        return started

    def answer(self, now):
        """A nurse has seen it. Return True if there was an alert to answer."""
        if self.active is None:
            return False
        for reason in [*self.since, self.active["reason"]]:
            self.quiet_until[reason] = now + QUIET_SECONDS
        self.active = None
        return True


def agreement(pairs):
    """Exact agreement and Cohen's kappa for (tracker score, nurse score) pairs."""
    count = len(pairs)
    same = sum(t == n for t, n in pairs) / count
    by_chance = sum(sum(t == c for t, _ in pairs) * sum(n == c for _, n in pairs)
                    for c in (0, 1, 2)) / count ** 2
    return same, None if by_chance >= 1 else (same - by_chance) / (1 - by_chance)


class Session:
    """Writes one CSV line per second and a plain-text summary at the end."""

    def __init__(self, patient, folder=REPORT_FOLDER):
        self.patient = re.sub(r"[^A-Za-z0-9_-]", "_", patient)
        folder.mkdir(exist_ok=True)
        self.base = folder / f"{self.patient}_{time.strftime('%Y-%m-%d_%H%M%S')}"
        self.file = open(f"{self.base}.csv", "w", newline="", encoding="utf-8")
        self.csv = csv.writer(self.file)
        self.csv.writerow(["time", "face_score", "looks", "pain_meter_percent", "movements", "alert", "nurse_score"])
        self.started = time.strftime("%Y-%m-%d %H:%M")
        self.scores, self.looks = Counter(), Counter()
        self.pain_samples = 0
        self.pain_seconds = {30: 0, 50: 0, 70: 0}
        self.pain_streak = {30: 0, 50: 0, 70: 0}
        self.pain_longest = {30: 0, 50: 0, 70: 0}
        self.alerts, self.pairs, self.note = [], [], ""

    def _row(self, monitor, alert="", nurse=""):
        score = monitor.face_score if monitor.state != "NO FACE" else None
        pain = getattr(monitor, "strengths", {}).get("PAIN") if score is not None else None
        self.csv.writerow([time.strftime("%H:%M:%S"), "" if score is None else score,
                           monitor.feeling, "" if pain is None else round(pain * 100, 1),
                           "; ".join(monitor.movements), alert, nurse])
        self.file.flush()  # keep what we have even if the laptop stops
        return score

    def second(self, monitor, alerts):
        score = self._row(monitor, alerts.active["reason"] if alerts.active else "")
        self.scores[score] += 1
        pain = getattr(monitor, "strengths", {}).get("PAIN") if monitor.state != "NO FACE" else None
        meter_label = monitor.feeling
        if pain is not None and pain >= .30:
            meter_label = "PAIN"
        self.looks[meter_label] += 1
        if pain is None:
            for threshold in self.pain_streak:
                self.pain_streak[threshold] = 0
            return
        self.pain_samples += 1
        for threshold in self.pain_streak:
            reached = pain > .70 if threshold == 70 else pain >= threshold / 100
            if reached:
                self.pain_seconds[threshold] += 1
                self.pain_streak[threshold] += 1
                self.pain_longest[threshold] = max(self.pain_longest[threshold], self.pain_streak[threshold])
            else:
                self.pain_streak[threshold] = 0

    def nurse(self, monitor, value):
        score = self._row(monitor, nurse=value)
        if score is not None:
            self.pairs.append((score, value))

    def alert(self, alert):
        self.alerts.append({**alert, "time": time.strftime("%H:%M:%S"), "waited": None})

    def answered(self, now):
        for entry in self.alerts:
            if entry["waited"] is None:
                entry["waited"] = now - entry["at"]

    def summary(self):
        total = sum(self.scores.values())

        lines = ["BEDSIDE FACE MONITOR - SESSION REPORT (prototype, not validated)",
                 f"Patient: {self.patient}    Started: {self.started}    "
                 f"Monitored: {total // 60} min {total % 60:02d} s", ""]
        lines += ["PAIN meter during visible-face samples:"]
        for threshold in (30, 50, 70):
            operator = ">" if threshold == 70 else ">="
            seconds = self.pain_seconds[threshold]
            share = seconds / self.pain_samples if self.pain_samples else 0
            longest = self.pain_longest[threshold]
            lines.append(f"  {operator}{threshold}%: {seconds} s ({share:.0%}); "
                         f"longest consecutive: {longest} s")
        lines += ["", "Meter expression label time:"]
        for name in METER_LABELS:
            seconds = self.looks[name]
            lines.append(f"  {name:<20} {seconds // 60} min {seconds % 60:02d} s  "
                         f"({seconds / total:.0%})" if total else
                         f"  {name:<20} 0 min 00 s  (0%)")
        lines += ["", "PAIN is counted in this label summary whenever the live PAIN meter is >=30%.",
                  "Raw face-score values remain in the per-second CSV.",
                  f"Alerts: {len(self.alerts)}"]
        for a in self.alerts:
            answer = ("NOT ANSWERED" if a["waited"] is None
                      else f"answered after {a['waited']:.0f} s")
            lines.append(f"  {a['time']}  {a['level']:<10}  {a['reason']:<20} {answer}")
        if self.pairs:
            same, kappa = agreement(self.pairs)
            distressed = [t for t, n in self.pairs if n >= 1]
            lines += ["", f"Nurse comparison: {len(self.pairs)} checks, same score in {same:.0%}, "
                          f"kappa {'n/a' if kappa is None else f'{kappa:.2f}'}",
                      f"Tracker said RELAXED for {distressed.count(0)} of {len(distressed)} "
                      "faces the nurse scored 1 or 2"]
        if self.note:
            lines += ["", self.note]
        lines += ["", "Estimates from the face only. Use with, never instead of, "
                      "a nurse's assessment."]
        return "\n".join(lines)

    def close(self):
        self.file.close()
        text = self.summary()
        Path(f"{self.base}_summary.txt").write_text(text + "\n", encoding="utf-8")
        return text


def sound():
    if sys.platform == "win32":
        import winsound
        threading.Thread(target=winsound.Beep, args=(1200, 600), daemon=True).start()
    else:
        print("\a", end="", flush=True)


def record_relaxed_face(camera, size, seconds=3.0):
    """Record the face to compare against. A nurse starts it once the patient is comfortable."""
    while True:
        et.wait_for_space(camera, size, ["Nurse: wait until the patient is comfortable.",
                                         "Then press SPACE to record the relaxed face."])
        samples, start = [], time.monotonic()
        while time.monotonic() - start < seconds or len(samples) < 10:
            frame, face = camera.read()
            if face and (not face.eyes_closed or time.monotonic() - start > 8):
                samples.append(et.movement_levels(face))
            canvas = et.blank(size)
            view = et.face_view(frame, face, size[0] * 3 // 5)
            et.paste(canvas, view, (size[0] - view.shape[1]) // 2, (size[1] - view.shape[0]) // 2)
            et.write(canvas, "Recording... stay relaxed" if face else "No face found",
                     (size[0] / 2, 40))
            et.show(canvas)
        relaxed = {k: float(np.median([s[k] for s in samples])) for k in et.MOVEMENTS}
        # A baseline taken during discomfort would hide later discomfort, so question it
        if (relaxed["brow lowered"] <= .35 and relaxed["mouth open"] <= .35
                and relaxed["eyes tightened"] <= .75):
            return relaxed
        if et.wait_for_space(camera, size, ["This face may not have been relaxed.",
                                            "SPACE = use it anyway    C = record again"]) != ord("c"):
            return relaxed


def draw(size, frame, face, monitor, alerts, patient, blind):
    """Camera picture with green dots on the left, the results on the right."""
    width, height = size
    scale = height / 900
    canvas = et.blank(size)
    view = et.face_view(frame, face, width * 5 // 8)
    et.paste(canvas, view, 10, (height - view.shape[0]) // 2)
    left, panel = width * 5 // 8 + 40, width * 3 // 8 - 70

    def line(message, y, factor=1.0, colour=(255, 255, 255)):
        cv2.putText(canvas, message, (left, int(height * y)), et.FONT, scale * factor,
                    colour, 2, cv2.LINE_AA)

    line(f"{patient}   {time.strftime('%H:%M:%S')}", .06, .9)  # moving clock = still running
    if blind:  # the nurse must not see the tracker's answer while scoring
        line("VALIDATION MODE", .20, 1.0, (0, 255, 255))
        line("Watch the patient, then press", .28, .7)
        line("0 relaxed, 1 tense, 2 grimacing", .33, .7)
        return canvas
    if alerts.active:
        colour = (0, 0, 200) if alerts.active["level"] == "CHECK NOW" else (0, 110, 220)
        cv2.rectangle(canvas, (left - 15, int(height * .09)),
                      (left + panel + 15, int(height * .25)), colour, -1)
        line(alerts.active["level"], .15, 1.4)
        line(alerts.active["reason"], .195, .7)
        line("Check the patient, then press A", .232, .6)
    score = monitor.face_score if monitor.state != "NO FACE" else None
    number = "" if score is None else f"{score} "
    line(f"Face score: {number}{SCORE_WORDS[score]}", .32, 1.0, SCORE_COLOURS[score])
    line(f"Looks: {monitor.feeling}", .39, .9, FEELING_COLOURS[monitor.feeling])
    line(f"Status: {monitor.state}", .45, .7, et.COLOURS[monitor.state])
    line(", ".join(monitor.movements[:2]), .50, .6, (200, 200, 200))
    for row, (name, strength) in enumerate(monitor.strengths.items()):
        y = .57 + row * .068
        line(name, y, .6)
        top = int(height * y) + 8
        cv2.rectangle(canvas, (left, top), (left + panel, top + 12), (60, 60, 60), -1)
        cv2.rectangle(canvas, (left, top), (left + int(panel * strength), top + 12),
                      FEELING_COLOURS[name], -1)
        mark = left + int(panel * et.FEELING_AT)
        cv2.line(canvas, (mark, top - 3), (mark, top + 15), (255, 255, 255), 2)
    line("Estimate from the face only. Check the patient.", .95, .55, (0, 255, 255))
    return canvas


def run(camera, size, monitor, session, validate=False):
    """Monitor until Q is pressed. Results collect in the session."""
    alerts, shown = Alerts(), None
    next_second = time.monotonic()
    next_sound = 0.0
    while True:
        frame, face = camera.read()
        now = time.monotonic()
        monitor.update(face, now)

        if not validate:
            new = alerts.update(monitor, now)
            if new:
                session.alert(new)
                next_sound = now
                print(f"{time.strftime('%H:%M:%S')}  *** {new['level']}: {new['reason']} ***")
            if alerts.active and now >= next_sound:
                sound()
                next_sound = now + (5 if alerts.active["level"] == "CHECK NOW" else 20)
            reading = (monitor.face_score, monitor.feeling)
            if reading != shown:  # print only when something changes
                shown = reading
                print(f"{time.strftime('%H:%M:%S')}  score {SCORE_WORDS[monitor.face_score]:<11} "
                      f"looks {monitor.feeling:<18} {', '.join(monitor.movements)}")

        if now >= next_second:
            session.second(monitor, alerts)
            next_second = max(next_second + 1, now)

        key = et.show(draw(size, frame, face, monitor, alerts, session.patient, validate))
        if key == ord("a") and alerts.answer(now):
            session.answered(now)
            print(f"{time.strftime('%H:%M:%S')}  alert answered")
        elif key in (ord("0"), ord("1"), ord("2")):
            session.nurse(monitor, int(chr(key)))
            print(f"{time.strftime('%H:%M:%S')}  nurse score {chr(key)} recorded")
        elif key == ord("r"):
            monitor = et.ExpressionMonitor(record_relaxed_face(camera, size))


def main():
    parser = argparse.ArgumentParser(description="Bedside face monitor (prototype)")
    parser.add_argument("--patient", default="BED", help="bed number or study code, not a name")
    parser.add_argument("--camera", type=int, default=0, help="camera number, default 0")
    parser.add_argument("--validate", action="store_true",
                        help="hide the tracker's reading while a nurse records scores")
    args = parser.parse_args()
    size = et.screen_size()
    camera = et.FaceCamera(args.camera)
    session = None
    try:
        cv2.namedWindow(et.WINDOW, cv2.WINDOW_NORMAL)
        cv2.setWindowProperty(et.WINDOW, cv2.WND_PROP_FULLSCREEN, cv2.WINDOW_FULLSCREEN)
        relaxed = record_relaxed_face(camera, size)
        session = Session(args.patient)
        run(camera, size, et.ExpressionMonitor(relaxed), session, args.validate)
    except KeyboardInterrupt:
        print("Monitoring ended.")
    except SystemExit as problem:  # e.g. the camera was unplugged: never stop silently
        print(f"*** MONITORING STOPPED: {problem} ***")
        sound()
        if session:
            session.note = f"MONITORING STOPPED EARLY: {problem}"
    finally:
        camera.close()
        cv2.destroyAllWindows()
        if session:
            print("\n" + session.close())
            print(f"\nSaved in {session.base.parent}")


if __name__ == "__main__":
    main()
