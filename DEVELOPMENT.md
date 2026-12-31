# CareBridge local development

CareBridge uses a Vite React frontend and a FastAPI backend. The Vite server proxies `/care`, `/patient-assist`, `/login`, and `/health` to the backend at `http://127.0.0.1:8000` by default.

## Start the backend

Open PowerShell window 1:

```powershell
cd "$HOME\Documents\CareBridgeSoundTest\backend"
.\.venv\Scripts\python.exe -m uvicorn main:app --reload --host 127.0.0.1 --port 8000
```

Confirm it is responding at `http://127.0.0.1:8000/health`.

## Start the frontend

Open PowerShell window 2:

```powershell
cd "$HOME\Documents\CareBridgeSoundTest\frontend"
npm.cmd run dev
```

Open `http://localhost:5173`. The nurse workspace sign-in calls the backend `/login` endpoint. For this local demo database, the seeded nurse account is `nurse01` / `nurse123`. The patient communication board can be opened from the sign-in page.

If the backend is listening on a different URL, set `CAREBRIDGE_API_TARGET` before starting Vite, for example:

```powershell
$env:CAREBRIDGE_API_TARGET = "http://127.0.0.1:8001"
npm.cmd run dev
```

## Local demo account setup

Only if the demo accounts are missing, run this once from the backend folder:

```powershell
.\.venv\Scripts\python.exe seed.py
```

This initializes sample users and records and resets demo account passwords. Do not run it against real or important data.

## Connected nurse workspace

The nurse sign-in uses FastAPI token authentication. Nurse dashboard snapshots, patient requests, request history and status changes, care progress, checklist updates, medication review, and nurse operational views use the backend. Nurse-only routes reject requests without a valid nurse token. The frontend refreshes the combined nurse dashboard periodically and displays unavailable states when data cannot be loaded.

Camera, microphone, facial, and breathing observations remain prototype signals. They are not validated clinical measurements and do not replace bedside checks or hospital call and emergency procedures. This local demo is not approved for clinical deployment.
