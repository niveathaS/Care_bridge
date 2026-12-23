# Live patient media development setup

This is a local development feature for synthetic demonstrations. It has not been clinically validated.

## Start

Run the backend and frontend in separate PowerShell windows from the CareBridge-dev folder.

Backend:
```powershell
cd "$HOME\Documents\CareBridgeProjects\CareBridge-dev\backend"
.\.venv\Scripts\python.exe -m uvicorn main:app --host 127.0.0.1 --port 8000
```

Frontend:
```powershell
cd "$HOME\Documents\CareBridgeProjects\CareBridge-dev\frontend"
npm.cmd run dev
```

Open the frontend address printed by Vite. Sign in as nurse, select a sample patient, and open the patient workspace using the link in the nurse portal footer. Select the same patient. Keep the patient screen visible in a separate window while using gaze selection.

Start the camera on the patient screen. The backend uses the webcam on the computer running the backend. Complete the five calibration targets. Enable the microphone and allow browser permission. The nurse can view the live image and select Listen to patient for audio. Stop camera and microphone on the patient screen when finished.

## Behavior and limits

The six request tiles stay in place during selection and confirmation. A continuous 2.5-second gaze at a tile opens the green Confirm button. A continuous 1.9-second gaze at Confirm submits the request. Cancel returns to the choices. Lost or stale gaze resets the hold. Manual controls remain available.

The browser requests noise suppression and echo cancellation where supported. It cannot guarantee that only the patient's voice is audible, and it does not classify vocalizations. The live audio uses a local WebRTC connection with no external relay configured. This is intended for local testing. Remote connections may require additional infrastructure.

Video and signaling are held in memory. This is a single-camera, single-listener development setup. The existing gaze estimator can be inaccurate. If calibration fails, use manual controls or retry calibration. Hospital deployment requires independent clinical evaluation, consent and approved clinical workflows. Continue using the hospital nurse-call system.
