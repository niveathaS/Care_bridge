"""Bedside breathing and movement monitor using a webcam.

    python body_monitor.py --patient BED-12              monitor
    python body_monitor.py --patient BED-12 --validate   compare with a nurse's breath counts

Keys: A answer an alert | R redraw the boxes | Q end and save
      Nurse breath count per minute: type the number, then ENTER

Student prototype, not a medical device and NOT an apnoea monitor. A chest can keep moving
while no air flows (obstructive apnoea), and a blanket or a turn can hide breathing.
No video or images are saved.
"""
import argparse
import csv
import math
import re
import time
from collections import Counter, deque

import cv2
import numpy as np

import eye_tracker as et
import face_tracker as ft

PROCESS_WIDTH = 640            # pictures are shrunk to this before analysis
WINDOW_SECONDS = 30.0          # breathing is measured over this much video
HZ = 10.0                      # even time grid for the breathing wave
BAND = (0.1, 0.8)              # 6 to 48 breaths per minute
NOT_SEEN_SHARE = 0.3           # motion below this share of the usual strength
SMALL_MOVE, LARGE_MOVE = 0.005, 0.04   # share of the bed box that changed
PIXEL_CHANGE = 12              # grey levels
LIGHT_JUMP = 15                # sudden brightness change of the whole picture
HEAD_FAR = 1.5                 # in face widths from the resting place
QUIET_SECONDS = 60.0

# Alert rules: (level, seconds the condition must last). Ward staff should set these.
# The breathing limits are the adult NEWS2 respiration bands.
RULES = {
    "BREATHING NOT SEEN": ("CHECK NOW", 30),
    "BREATHING 8 OR LESS, OR 25+": ("CHECK NOW", 30),
    "BREATHING 9-11 OR 21-24": ("CHECK SOON", 60),
    "CANNOT MEASURE BREATHING": ("CHECK SOON", 120),
    "STRONG CONTINUOUS MOVEMENT": ("CHECK NOW", 11),
    "CAMERA UNAVAILABLE": ("CHECK SOON", 5),
    "RESTLESS": ("CHECK SOON", 0),
    "NO MOVEMENT WITH EYES OPEN": ("CHECK SOON", 30),
    "HEAD FAR FROM RESTING PLACE": ("CHECK SOON", 5),
}
URGENCY = {"CHECK SOON": 1, "CHECK NOW": 2}


# ---------------------------------------------------------------- breathing
class Breathing:
    """Breaths per minute from the motion inside the chest box."""

    def __init__(self):
        self.samples = deque()             # (time, sideways speed, up-down speed)
        self.usual = deque(maxlen=120)     # motion strength while clearly measured
        self.rates = deque(maxlen=5)

    def reset(self):
        self.samples.clear()
        self.rates.clear()

    def add(self, now, vx, vy):
        self.samples.append((now, vx, vy))
        while now - self.samples[0][0] > WINDOW_SECONDS:
            self.samples.popleft()

    def span(self):
        return self.samples[-1][0] - self.samples[0][0] if self.samples else 0.0

    def wave(self, seconds=WINDOW_SECONDS):
        """Chest speed along its main direction, averaged onto an even time grid."""
        data = np.array(self.samples)
        start = max(data[0, 0], data[-1, 0] - seconds)
        data = data[data[:, 0] >= start]
        bins = ((data[:, 0] - start) * HZ).astype(int)
        grid = np.arange(bins[-1] + 1)
        count = np.bincount(bins)
        filled = count > 0
        xy = np.column_stack([
            np.interp(grid, grid[filled], np.bincount(bins, data[:, k])[filled] / count[filled])
            for k in (1, 2)])
        xy -= xy.mean(axis=0)
        main = np.linalg.svd(xy, full_matrices=False)[2][0]  # works for any camera angle
        return xy @ main

    def strength(self, seconds):
        """Size of the motion at breathing speeds over the last few seconds."""
        wave = self.wave(seconds)
        parts = np.fft.rfft(wave)
        freqs = np.fft.rfftfreq(len(wave), 1 / HZ)
        parts[(freqs < BAND[0]) | (freqs > BAND[1])] = 0
        return float(np.fft.irfft(parts, len(wave)).std())

    def rate(self):
        """Breaths per minute, or None when there is no clear rhythm."""
        if self.span() < 20:
            return None
        wave = self.wave()
        power = np.abs(np.fft.rfft(wave * np.hanning(len(wave)), 4096)) ** 2
        freqs = np.fft.rfftfreq(4096, 1 / HZ)
        band = (freqs >= BAND[0]) & (freqs <= BAND[1])
        peak = freqs[band][np.argmax(power[band])]
        half = (np.abs(freqs - peak / 2) <= 0.05) & band
        # Breathing is not a pure sine wave: do not mistake its double for the rate
        if half.any() and power[half].max() > 0.35 * power[band].max():
            peak = freqs[half][np.argmax(power[half])]
        rhythm = (np.abs(freqs - peak) <= 0.07) | (np.abs(freqs - 2 * peak) <= 0.07)
        steady = power[rhythm & band].sum() / power[band].sum()
        noise = power[freqs > 2.0].mean()  # nothing breathes this fast
        if steady < 0.6 or power[band].mean() < 4 * noise:
            return None
        return peak * 60


def chest_motion(before, after, box):
    """Average movement of the textured parts inside the chest box, in pixels."""
    x, y, w, h = box
    size = (128, max(32, 128 * h // w))
    a = cv2.resize(before[y:y + h, x:x + w], size)
    b = cv2.resize(after[y:y + h, x:x + w], size)
    flow = cv2.calcOpticalFlowFarneback(a, b, None, 0.5, 3, 15, 3, 5, 1.2, 0)
    weight = np.abs(cv2.Sobel(a, cv2.CV_32F, 1, 0)) + np.abs(cv2.Sobel(a, cv2.CV_32F, 0, 1)) + 1e-6
    scale = w / size[0]
    return (float((flow[..., 0] * weight).sum() / weight.sum()) * scale,
            float((flow[..., 1] * weight).sum() / weight.sum()) * scale)


def shrink(frame):
    height = frame.shape[0] * PROCESS_WIDTH // frame.shape[1]
    return cv2.resize(frame, (PROCESS_WIDTH, height))


def head_position(face):
    """Centre and width of the face in camera pixels."""
    x, y = face.points.mean(axis=0)
    return float(x), float(y), float(np.ptp(face.points[:, 0]))


class Body:
    """Movement, breathing and head position from one camera."""

    def __init__(self, chest, bed, head=None, reposition_seconds=7200, now=0.0):
        self.chest, self.bed, self.head = chest, bed, head
        self.reposition_seconds = reposition_seconds
        self.breathing = Breathing()
        self.previous, self.time, self.mask = None, now, None
        self.shares, self.history = deque(), deque()
        self.level, self.movement, self.last_big = 0.0, "STILL", now
        self.rate, self.status = None, "MEASURING"
        self.not_seen = self.head_far = False
        self.next_estimate = now

    def update(self, frame, face, now):
        grey = cv2.GaussianBlur(cv2.cvtColor(shrink(frame), cv2.COLOR_BGR2GRAY), (5, 5), 0)
        # A dark, blank or severely underexposed image is not evidence of breathing.
        # Reset the signal window and report unavailable until image quality recovers.
        if float(grey.mean()) < 14.0 or float(grey.std()) < 3.0:
            self.previous, self.time = grey, now
            self.mask = np.zeros(grey.shape, bool)
            self.breathing.reset()
            self.rate, self.not_seen, self.head_far = None, False, False
            self.movement, self.level, self.status = "UNKNOWN", 0.0, "CAMERA UNAVAILABLE"
            return
        if self.previous is None:
            self.previous, self.time = grey, now
            self.mask = np.zeros(grey.shape, bool)
            return
        elapsed = max(now - self.time, 1e-3)
        lighting = abs(float(grey.mean()) - float(self.previous.mean())) > LIGHT_JUMP
        self.mask = cv2.absdiff(grey, self.previous) > PIXEL_CHANGE
        if lighting:  # a lamp switched on is not the patient moving
            self.mask[:] = False
            self.breathing.reset()
        x, y, w, h = self.bed
        self.shares.append((now, float(self.mask[y:y + h, x:x + w].mean())))
        while now - self.shares[0][0] > 1.0:
            self.shares.popleft()
        self.level = float(np.mean([share for _, share in self.shares]))
        self.movement = ("LARGE" if self.level >= LARGE_MOVE
                         else "SMALL" if self.level >= SMALL_MOVE else "STILL")
        if self.movement == "LARGE":
            self.last_big = now
            self.breathing.reset()  # breathing cannot be measured while the body moves
        elif not lighting:
            dx, dy = chest_motion(self.previous, grey, self.chest)
            self.breathing.add(now, dx / elapsed, dy / elapsed)
        self.previous, self.time = grey, now

        self.history.append((now, self.movement == "LARGE"))
        while now - self.history[0][0] > 120:
            self.history.popleft()
        self.head_far = False
        if face is not None and self.head is not None:
            x, y, _ = head_position(face)
            self.head_far = math.hypot(x - self.head[0], y - self.head[1]) > HEAD_FAR * self.head[2]
        if now >= self.next_estimate:
            self.next_estimate = now + 1
            self._estimate()

    def _estimate(self):
        self.not_seen, self.rate = False, None
        if self.movement == "LARGE":
            self.status = "MOVING"
        elif self.breathing.span() < 12:
            self.status = "MEASURING"
        else:
            strength = self.breathing.strength(12)
            usual = self.breathing.usual
            if len(usual) >= 10 and strength < NOT_SEEN_SHARE * np.median(usual):
                self.not_seen, self.status = True, "NOT SEEN"
                self.breathing.rates.clear()
                return
            rate = self.breathing.rate()
            if rate is None:
                self.status = "MEASURING" if self.breathing.span() < 20 else "NOT CLEAR"
                return
            usual.append(strength)
            self.breathing.rates.append(rate)
            self.rate = round(float(np.median(self.breathing.rates)))
            self.status = "MEASURED"

    def restless(self):
        if not self.history or self.history[-1][0] - self.history[0][0] < 110:
            return False
        return np.mean([large for _, large in self.history]) > 0.3


def breathing_band(body):
    if body.not_seen:
        return "NOT SEEN"
    if body.rate is None:
        return "NOT MEASURED"
    if body.rate <= 8 or body.rate >= 25:
        return "8 OR LESS, OR 25+"
    if body.rate <= 11 or body.rate >= 21:
        return "9-11 OR 21-24"
    return "12-20"


def conditions(body, now):
    band = breathing_band(body)
    return {
        "BREATHING NOT SEEN": body.not_seen and body.status != "CAMERA UNAVAILABLE",
        "BREATHING 8 OR LESS, OR 25+": band == "8 OR LESS, OR 25+",
        "BREATHING 9-11 OR 21-24": band == "9-11 OR 21-24",
        "CANNOT MEASURE BREATHING": band == "NOT MEASURED" and body.movement != "LARGE",
        "STRONG CONTINUOUS MOVEMENT": body.movement == "LARGE",
        "CAMERA UNAVAILABLE": body.status == "CAMERA UNAVAILABLE",
        "RESTLESS": body.restless(),
        # The API supplies this condition only when a face is visible, eyes are
        # open and the camera image is usable. Without those cues it stays false.
        "NO MOVEMENT WITH EYES OPEN": False,
        "HEAD FAR FROM RESTING PLACE": body.head_far,
    }


class Alarm:
    """Starts an alert when a condition lasts long enough. It stays until a nurse answers."""

    def __init__(self):
        self.since, self.quiet_until, self.active = {}, {}, None

    def update(self, true_now, now):
        started = None
        for reason, (level, needed) in RULES.items():
            if not true_now.get(reason):
                self.since.pop(reason, None)
                continue
            lasted = now - self.since.setdefault(reason, now)
            if lasted < needed or now < self.quiet_until.get(reason, 0):
                continue
            if self.active is None or URGENCY[level] > URGENCY[self.active["level"]]:
                self.active = started = {"level": level, "reason": reason, "at": now}
        return started

    def answer(self, now):
        if self.active is None:
            return False
        for reason in [*self.since, self.active["reason"]]:
            self.quiet_until[reason] = now + QUIET_SECONDS
        self.active = None
        return True


# ---------------------------------------------------------------- report
def span_text(seconds):
    return f"{int(seconds) // 60} min {int(seconds) % 60:02d} s"


class Report:
    """One CSV line per second and a plain-text summary at the end."""

    def __init__(self, patient, folder=ft.REPORT_FOLDER):
        self.patient = re.sub(r"[^A-Za-z0-9_-]", "_", patient)
        folder.mkdir(exist_ok=True)
        self.base = folder / f"{self.patient}_breathing_{time.strftime('%Y-%m-%d_%H%M%S')}"
        self.file = open(f"{self.base}.csv", "w", newline="", encoding="utf-8")
        self.csv = csv.writer(self.file)
        self.csv.writerow(["time", "breaths_per_min", "breathing", "movement_percent", "movement",
                           "head_far", "alert", "nurse_count"])
        self.started = time.strftime("%Y-%m-%d %H:%M")
        self.seconds, self.rates, self.alerts, self.counts = Counter(), [], [], []
        self.total, self.longest_still, self.note = 0, 0.0, ""

    def _row(self, body, alert="", nurse=""):
        self.csv.writerow([time.strftime("%H:%M:%S"), "" if body.rate is None else body.rate,
                           body.status, f"{body.level * 100:.1f}", body.movement,
                           int(body.head_far), alert, nurse])
        self.file.flush()

    def second(self, body, alarm, now):
        self.total += 1
        self.seconds[body.movement] += 1
        self.seconds[breathing_band(body)] += 1
        if body.rate is not None:
            self.rates.append(body.rate)
        self.longest_still = max(self.longest_still, now - body.last_big)
        self._row(body, alarm.active["reason"] if alarm.active else "")

    def nurse(self, body, counted, estimate):
        self.counts.append((estimate, counted))
        self._row(body, nurse=counted)

    def alert(self, alert):
        self.alerts.append({**alert, "time": time.strftime("%H:%M:%S"), "waited": None})

    def answered(self, now):
        for entry in self.alerts:
            if entry["waited"] is None:
                entry["waited"] = now - entry["at"]

    def summary(self):
        total = max(self.total, 1)

        def share(key):
            return f"{span_text(self.seconds[key])}  ({self.seconds[key] / total:.0%})"

        lines = ["BEDSIDE BREATHING AND MOVEMENT - SESSION REPORT (prototype, not validated)",
                 f"Patient: {self.patient}    Started: {self.started}    "
                 f"Monitored: {span_text(self.total)}", "",
                 "Breathing (breaths per minute)",
                 f"  Measured for {span_text(len(self.rates))}  ({len(self.rates) / total:.0%})"]
        if self.rates:
            lines.append(f"  Middle value {np.median(self.rates):.0f}, lowest {min(self.rates)}, "
                         f"highest {max(self.rates)}")
        lines += [f"  {key:<20} {share(key)}" for key in
                  ("12-20", "9-11 OR 21-24", "8 OR LESS, OR 25+", "NOT SEEN", "NOT MEASURED")]
        lines += ["", "Movement",
                  f"  Still {self.seconds['STILL'] / total:.0%}, "
                  f"small {self.seconds['SMALL'] / total:.0%}, "
                  f"large {self.seconds['LARGE'] / total:.0%}",
                  f"  Longest time without a big movement: {span_text(self.longest_still)}",
                  "", f"Alerts: {len(self.alerts)}"]
        for a in self.alerts:
            answer = ("NOT ANSWERED" if a["waited"] is None
                      else f"answered after {a['waited']:.0f} s")
            lines.append(f"  {a['time']}  {a['level']:<10}  {a['reason']:<28} {answer}")
        if self.counts:
            pairs = [(e, c) for e, c in self.counts if e is not None]
            lines += ["", f"Nurse breath counts: {len(self.counts)}, "
                          f"no tracker reading for {len(self.counts) - len(pairs)}"]
            if pairs:
                gaps = [e - c for e, c in pairs]
                lines.append(f"  Average difference {np.mean(np.abs(gaps)):.1f} per minute; "
                             f"tracker minus nurse {np.mean(gaps):+.1f}")
        if self.note:
            lines += ["", self.note]
        lines += ["", "Camera estimates only. Not an apnoea monitor. Check the patient."]
        return "\n".join(lines)

    def close(self):
        self.file.close()
        text = self.summary()
        self.base.with_name(self.base.name + "_summary.txt").write_text(text + "\n",
                                                                       encoding="utf-8")
        return text


# ---------------------------------------------------------------- screen
def draw(size, frame, body, alarm, patient, validate=False, typed=""):
    """Camera picture on the left (boxes, green dots on movement), results on the right."""
    width, height = size
    scale = height / 900
    canvas = et.blank(size)
    view = shrink(frame)
    for (x, y, w, h), colour in ((body.bed, (150, 150, 150)), (body.chest, (255, 255, 0))):
        cv2.rectangle(view, (x, y), (x + w, y + h), colour, 2)
    if body.mask is not None:
        for y, x in zip(*np.nonzero(body.mask[::6, ::6]), strict=True):
            cv2.circle(view, (int(x) * 6, int(y) * 6), 2, (0, 255, 0), -1)
    view = cv2.resize(view, (width * 5 // 8, width * 5 // 8 * view.shape[0] // view.shape[1]))
    et.paste(canvas, view, 10, (height - view.shape[0]) // 2)
    left, panel = width * 5 // 8 + 40, width * 3 // 8 - 70

    def line(message, y, factor=1.0, colour=(255, 255, 255)):
        cv2.putText(canvas, message, (left, int(height * y)), et.FONT, scale * factor,
                    colour, 2, cv2.LINE_AA)

    line(f"{patient}   {time.strftime('%H:%M:%S')}", .06, .9)  # moving clock = still running
    if validate:  # the nurse must not see the tracker's answer while counting
        line("VALIDATION MODE", .20, 1.0, (0, 255, 255))
        line("Count chest rises for 60 s,", .28, .7)
        line("type the number, press ENTER", .33, .7)
        line(f"Your count: {typed}", .42, 1.0)
        return canvas
    if alarm.active:
        colour = (0, 0, 200) if alarm.active["level"] == "CHECK NOW" else (0, 110, 220)
        cv2.rectangle(canvas, (left - 15, int(height * .09)),
                      (left + panel + 15, int(height * .25)), colour, -1)
        line(alarm.active["level"], .15, 1.4)
        line(alarm.active["reason"], .195, .6)
        line("Check the patient, then press A", .232, .6)
    band = breathing_band(body)
    colour = {"12-20": (0, 200, 0), "9-11 OR 21-24": (0, 165, 255),
              "8 OR LESS, OR 25+": (0, 0, 255), "NOT SEEN": (0, 0, 255)}.get(band, (180, 180, 180))
    line("Breathing", .31, .8, (160, 160, 160))
    line(f"{body.rate} / min" if body.rate is not None else body.status, .39, 1.6, colour)

    top, bottom = int(height * .42), int(height * .58)
    cv2.rectangle(canvas, (left, top), (left + panel, bottom), (40, 40, 40), -1)
    if body.breathing.span() > 2:
        wave = body.breathing.wave()
        wave = wave / (np.abs(wave).max() + 1e-6)
        xs = left + np.arange(len(wave)) * panel // int(WINDOW_SECONDS * HZ)
        ys = (top + bottom) // 2 - (wave * (bottom - top) * 0.45).astype(int)
        cv2.polylines(canvas, [np.column_stack([xs, ys]).astype(np.int32)], False, (0, 255, 0), 2)
    line("Chest motion, last 30 s", .61, .55, (160, 160, 160))

    line(f"Movement: {body.movement}", .69, 1.0)
    y = int(height * .71)
    cv2.rectangle(canvas, (left, y), (left + panel, y + 14), (60, 60, 60), -1)
    cv2.rectangle(canvas, (left, y), (left + int(panel * min(body.level / .15, 1)), y + 14),
                  (0, 255, 0), -1)
    line(f"No big movement for {int((body.time - body.last_big) // 60)} min", .79, .65)
    head = ("not tracked" if body.head is None
            else "FAR from resting place" if body.head_far else "at resting place")
    line(f"Head: {head}", .84, .65)
    line("Not an apnoea monitor. Check the patient.", .95, .55, (0, 255, 255))
    return canvas


def setup_boxes(camera):
    """The nurse draws the chest box and the bed box on a still picture."""
    for _ in range(15):  # let the camera settle its brightness
        frame, face = camera.read()
    picture = cv2.resize(shrink(frame), None, fx=2, fy=2)
    boxes = []
    for title in ("1. Drag a box on the CHEST and TUMMY, then press ENTER",
                  "2. Drag a box around the WHOLE BED, then press ENTER"):
        for _ in range(3):
            x, y, w, h = cv2.selectROI(title, picture, showCrosshair=False)
            if w >= 80 and h >= 80:
                break
        else:
            raise SystemExit("Setup cancelled: no box was drawn.")
        cv2.destroyWindow(title)
        boxes.append((x // 2, y // 2, w // 2, h // 2))
    return boxes[0], boxes[1], head_position(face) if face is not None else None


def run(camera, size, body, report, validate=False):
    """Monitor until Q (ends) or R (returns True so the boxes can be redrawn)."""
    alarm, typed, recent = Alarm(), "", deque()
    next_second = next_print = time.monotonic()
    next_sound = 0.0
    while True:
        frame, face = camera.read()
        now = time.monotonic()
        body.update(frame, face, now)

        if not validate:
            new = alarm.update(conditions(body, now), now)
            if new:
                report.alert(new)
                next_sound = now
                print(f"{time.strftime('%H:%M:%S')}  *** {new['level']}: {new['reason']} ***")
            if alarm.active and now >= next_sound:
                ft.sound()
                next_sound = now + (5 if alarm.active["level"] == "CHECK NOW" else 20)

        if now >= next_second:
            report.second(body, alarm, now)
            recent.append((now, body.rate))
            while now - recent[0][0] > 60:
                recent.popleft()
            next_second = max(next_second + 1, now)
        if not validate and now >= next_print:
            rate = f"{body.rate}/min" if body.rate is not None else body.status
            print(f"{time.strftime('%H:%M:%S')}  breathing {rate:<10} movement {body.movement}")
            next_print = now + 10

        key = et.show(draw(size, frame, body, alarm, report.patient, validate, typed))
        if key == ord("a") and alarm.active:
            if alarm.active["reason"] == "NOT MOVED - CHECK POSITION":
                body.last_big = now  # the nurse has checked or turned the patient
            alarm.answer(now)
            report.answered(now)
        elif ord("0") <= key <= ord("9"):
            typed = (typed + chr(key))[-2:]
        elif key == 8:
            typed = ""
        elif key in (10, 13) and typed:
            readings = [rate for _, rate in recent if rate is not None]
            estimate = round(float(np.median(readings))) if len(readings) >= 30 else None
            report.nurse(body, int(typed), estimate)
            print(f"Nurse count {typed} recorded")
            typed = ""
        elif key == ord("r"):
            return True


def main():
    parser = argparse.ArgumentParser(description="Breathing and movement monitor (prototype)")
    parser.add_argument("--patient", default="BED", help="bed number or study code, not a name")
    parser.add_argument("--camera", type=int, default=0, help="camera number, default 0")
    parser.add_argument("--validate", action="store_true",
                        help="hide the readings while a nurse counts breaths")
    parser.add_argument("--reposition-minutes", type=float, default=120,
                        help="alert after this long without a big movement (ward policy)")
    args = parser.parse_args()
    size = et.screen_size()
    camera = et.FaceCamera(args.camera)
    report = None
    try:
        redraw = True
        while redraw:
            chest, bed, head = setup_boxes(camera)
            report = report or Report(args.patient)
            cv2.namedWindow(et.WINDOW, cv2.WINDOW_NORMAL)
            cv2.setWindowProperty(et.WINDOW, cv2.WND_PROP_FULLSCREEN, cv2.WINDOW_FULLSCREEN)
            body = Body(chest, bed, head, args.reposition_minutes * 60, time.monotonic())
            redraw = run(camera, size, body, report, args.validate)
            cv2.destroyAllWindows()
    except KeyboardInterrupt:
        print("Monitoring ended.")
    except SystemExit as problem:  # e.g. the camera was unplugged: never stop silently
        print(f"*** MONITORING STOPPED: {problem} ***")
        ft.sound()
        if report:
            report.note = f"MONITORING STOPPED EARLY: {problem}"
    finally:
        camera.close()
        cv2.destroyAllWindows()
        if report:
            print("\n" + report.close())
            print(f"\nSaved in {report.base.parent}")


if __name__ == "__main__":
    main()
