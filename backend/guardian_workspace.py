"""Guardian view of the patients linked to the signed-in account."""
from contextlib import closing

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from auth import get_current_user
from care_workflow import connect
from care_workspace import initialize
from database import get_db
from models import GuardianPatient, User

router = APIRouter(prefix="/care/guardian")


@router.get("/workspace")
def workspace(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    if user.role != "guardian":
        raise HTTPException(403, "Guardian workspace required")
    linked_ids = [row.patient_id for row in db.query(GuardianPatient).filter(
        GuardianPatient.guardian_id == user.id).all()]
    patients = []
    with closing(connect()) as care:
        initialize(care)
        for legacy_id in linked_ids:
            patient = care.execute("SELECT id,name,room,age,gender FROM patients WHERE source='caretrace' AND source_patient_id=?", (legacy_id,)).fetchone()
            if not patient:
                continue
            pid = patient["id"]
            progress = care.execute("SELECT status,updated FROM workspace_progress WHERE patient_id=?", (pid,)).fetchone()
            review = care.execute("SELECT status,updated FROM workspace_medication_review WHERE patient_id=?", (pid,)).fetchone()
            requests = [dict(row) for row in care.execute("SELECT need,status,created FROM requests WHERE patient_id=? ORDER BY created DESC LIMIT 20", (pid,))]
            patients.append({**dict(patient), "progress": dict(progress) if progress else None,
                             "medication_review": dict(review) if review else None, "requests": requests})
    return {"patients": patients}
