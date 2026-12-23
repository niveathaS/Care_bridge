# CareBridge gaze workflow

This is an experimental local communication aid. Webcam landmarks and estimated gaze are not clinical measurements.

## Run in the portal

1. Start the backend and frontend in separate PowerShell windows.
2. Sign in as nurse, select a patient and open the patient workspace. The local list contains the five communication demo records and the older CARETRACE synthetic "Patient A" record. The page shows every available room, age, gender and care note. Missing fields stay marked as unrecorded.
3. Start the camera and confirm the live face view. Press Start calibration or Space. The communication board fills the screen to match the CMD tracker.
4. Follow the same 19 calibration dots, then six independent check dots in the CMD tracker's alternating upper/lower order. The browser uses the same coordinates.
5. Review the cursor and accuracy report, including typical pixel error, right-tile rate, row accuracy and selectable rate. Start selection with the button or Space when validation passes.
6. Hold one of the six request tiles for 2.5 seconds. The page then shows a separate screen with green Confirm on the left and Cancel on the right. Look away from both buttons briefly, then hold Confirm for 1.9 seconds to send the request to the nurse.
7. Use Pause selection or Stop camera when finished. Manual buttons remain available.

Each dot starts large and yellow, shrinks over the 1-second settle, then turns green while eye samples are recorded for 1.5 seconds. Moving or resizing the board requires recalibration. A blink, missing face, changed head position or stale frame can pause selection. The six check targets are separate from the training targets. Failed checks keep gaze selection off. C restarts calibration, V toggles the gaze cursor and Escape stops the camera.

The live preview shows the face landmarks used by the tracker. Face labels describe visible movements only and do not identify a patient's feelings.

## Optional standalone camera test

Stop the backend first so the webcam is free. From the backend folder run

```powershell
.\.venv\Scripts\python.exe .\eye_tracking\camera_test.py
```

Press Q in the camera window to close it. The older standalone gaze scripts and calibration_data.json remain available for experiments. The portal calibrates its own session in memory and does not use that JSON file.

## Limits

The thresholds are experimental and have not been clinically validated. Use sample data and keep the hospital nurse-call system available. A webcam cursor can be inaccurate even when checks pass. Hospital use requires independent evaluation with clinical staff and appropriate oversight.
