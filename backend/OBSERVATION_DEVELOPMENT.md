# Simulated observation review queue

This first development step records synthetic observations and creates a review queue. It does not connect to a camera or microphone, infer emotions, diagnose pain, or deliver live clinical alarms. It is separate from confirmed patient requests.

Start the backend from the backend folder:

```powershell
.\.venv\Scripts\python.exe -m uvicorn main:app --host 127.0.0.1 --port 8000
```

Open http://127.0.0.1:8000/docs to explore the endpoints.

## Send a synthetic observation in PowerShell

```powershell
$body = @{
    event_id = [guid]::NewGuid().ToString()
    patient_id = 1
    mode = "simulation"
    kind = "facial_grimace"
    quality = "usable"
} | ConvertTo-Json
Invoke-RestMethod -Method Post -Uri "http://127.0.0.1:8000/care/observations" -ContentType "application/json" -Body $body
Invoke-RestMethod -Uri "http://127.0.0.1:8000/care/observation-alerts?patient_id=1"
```

Use a new event ID for a new observation. Repeating the same ID and data returns the original result. The queue groups active alerts by patient and observation kind. A new observation reopens an acknowledged alert. Uncertain observations are stored without an alert. Camera and microphone unavailable observations use quality "unavailable" and create monitoring-issue entries.

Other kinds are vocalization, hand_movement, body_movement, camera_unavailable and microphone_unavailable.

## Review lifecycle

GET /care/observation-alerts/{alert_id} returns the reason, recent observations, status and history. POST /care/observation-alerts/{alert_id}/transition accepts a status of "acknowledged" or "resolved" and the current integer version. A pending alert must be acknowledged before it can be resolved. Refresh after a conflict.

Run tests from the backend folder:

```powershell
.\.venv\Scripts\python.exe -m unittest discover -s tests -p test_observation_alerts.py
```

## Limits

The rules are demonstration rules. Clinical thresholds, patient identity and staff workflows, independent evaluation, oversight and hospital integration remain future work. No patient audio or video is stored. Use synthetic data only.
