# Patient sound monitor

Microphone panel under the bedside face monitor. It listens while the face monitor runs, names
human sounds with Google's YAMNet model on this computer, and ignores other noise. Face detection
is unchanged. **Prototype: not validated, not a medical device.**

## Alerts (shown on the page and in the nurse's face monitor list)

| Sound | Alert |
|---|---|
| Screaming, shouting | CHECK NOW |
| Crying, moaning or groaning, panting | CHECK SOON |
| Coughing, gasping or wheezing | CHECK SOON when heard 3 times in 60 s (or gasping for 4 s) |
| Talking, laughing, snoring, sneezing, sighing, hiccup | listed only |

The model has **no class for choking or vomiting**, so it cannot report them.

## Measured on public recordings (not hospital audio)

Half of the recordings were used to set thresholds, half to measure. Two rules were adjusted
after the first measurement, so treat these figures as optimistic.

| Sound | Named correctly | Raised an alert |
|---|---|---|
| Screaming (32) | 72% | 78% |
| Crying, baby (24) / adult (13) | 100% / 69% | 96% / 85% |
| Coughing (53) | 100% | single coughs should not alert: 7-21% did |
| Snoring (24), sneezing (59) | 100%, about 80% | not alert sounds |
| Moaning (23) | 39% | 39% |
| Outside noise (120: machines, vehicles, animals, doors) | 15% wrongly taken as human | 3% |
| Yawning (28), heavy breathing (24) | - | 36%, 29% false alerts |
| Speech (5 recordings) | all "talking" | 0 |

Sources: [ESC-50](https://github.com/karolpiczak/ESC-50) (CC BY-NC) and the sample of the
[Nonverbal Vocalization Dataset](https://github.com/deeplyinc/Nonverbal-Vocalization-Dataset)
(CC BY-NC-ND), plus speech samples. None of this audio is in this repository.

## Privacy and limits

- Clips are saved only when the consent box is ticked, in `backend/sound_reports/` (ignored by Git).
- One microphone cannot tell the patient from a visitor or a TV. Keep it close to the patient.
- The app has no login: keep the backend on this computer.
- Rules and thresholds are at the top of `sound_core.py`.
