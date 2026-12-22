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
app.include_router(care_router)
