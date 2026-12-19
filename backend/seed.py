from database import SessionLocal, engine, Base
from models import User, Patient, NursePatient, GuardianPatient
from security import hash_password

# Initialize database tables
Base.metadata.create_all(bind=engine)

db = SessionLocal()

try:

    # --------------------------------
    # 1. CREATE NURSE ACCOUNT
    # --------------------------------

    nurse = db.query(User).filter(
        User.email == "nurse01"
    ).first()

    if not nurse:
        nurse = User(
            name="Demo Nurse",
            email="nurse01",
            password_hash=hash_password("nurse123"),
            role="nurse"
        )
        db.add(nurse)
        db.flush()
    else:
        nurse.name = "Demo Nurse"
        nurse.password_hash = hash_password("nurse123")
        nurse.role = "nurse"

    # --------------------------------
    # 2. CREATE GUARDIAN ACCOUNT
    # --------------------------------

    guardian = db.query(User).filter(
        User.email == "guardian01"
    ).first()

    if not guardian:
        guardian = User(
            name="Demo Guardian",
            email="guardian01",
            password_hash=hash_password("guard123"),
            role="guardian"
        )
        db.add(guardian)
        db.flush()
    else:
        guardian.name = "Demo Guardian"
        guardian.password_hash = hash_password("guard123")
        guardian.role = "guardian"

    # --------------------------------
    # 3. CREATE SYNTHETIC PATIENT
    # --------------------------------

    patient = db.query(Patient).filter(
        Patient.name == "Patient A"
    ).first()

    if not patient:
        patient = Patient(
            name="Patient A",
            age=65,
            gender="Not specified",
            care_notes="Synthetic demonstration record"
        )
        db.add(patient)
        db.flush()

    # --------------------------------
    # 4. ASSIGN NURSE TO PATIENT
    # --------------------------------

    nurse_assignment = db.query(NursePatient).filter(
        NursePatient.nurse_id == nurse.id,
        NursePatient.patient_id == patient.id
    ).first()

    if not nurse_assignment:
        db.add(
            NursePatient(
                nurse_id=nurse.id,
                patient_id=patient.id
            )
        )

    # --------------------------------
    # 5. ASSIGN GUARDIAN TO PATIENT
    # --------------------------------

    guardian_assignment = db.query(GuardianPatient).filter(
        GuardianPatient.guardian_id == guardian.id,
        GuardianPatient.patient_id == patient.id
    ).first()

    if not guardian_assignment:
        db.add(
            GuardianPatient(
                guardian_id=guardian.id,
                patient_id=patient.id
            )
        )

    # --------------------------------
    # 6. SAVE CHANGES
    # --------------------------------

    db.commit()

    print("\nCARETRACE database initialized!")
    print("--------------------------------")
    print("Nurse username    : nurse01")
    print("Nurse password    : nurse123")
    print("--------------------------------")
    print("Guardian username : guardian01")
    print("Guardian password : guard123")
    print("--------------------------------")
    print("Patient           : Patient A")
    print("--------------------------------")

except Exception as e:
    db.rollback()
    print("Database initialization failed:", e)

finally:
    db.close()