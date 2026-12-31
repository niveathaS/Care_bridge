from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from auth import router as auth_router
from database import engine, Base
import models

app = FastAPI(
    title="CARETRACE API",
    description="Backend API for CARETRACE AI",
    version="1.0.0"
)
app.include_router(auth_router)

# Initialize database tables
Base.metadata.create_all(bind=engine)

# CORS configuration
app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:5173"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.get("/")
def home():
    return {
        "message": "CARETRACE backend is running successfully!",
        "status": "active"
    }


@app.get("/health")
def health_check():
    return {
        "status": "healthy"
    }
from care_workflow import router as care_router
from patient_requests import router as patient_router
app.include_router(care_router)
app.include_router(patient_router)

from care_workspace import router as workspace_router
app.include_router(workspace_router)

from observation_alerts import router as observation_router
app.include_router(observation_router)

from live_media import router as live_router
app.include_router(live_router)

from noise_alerts import router as noise_router
app.include_router(noise_router)

from face_monitor_api import router as face_monitor_router
app.include_router(face_monitor_router)

from body_monitor_api import router as body_monitor_router
app.include_router(body_monitor_router)

from model_outputs import router as model_outputs_router
app.include_router(model_outputs_router)

from sound_monitor import router as sound_monitor_router
app.include_router(sound_monitor_router)

from nurse_operations import router as nurse_operations_router
app.include_router(nurse_operations_router)

from guardian_workspace import router as guardian_workspace_router
app.include_router(guardian_workspace_router)
