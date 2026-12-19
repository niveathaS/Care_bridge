from sqlalchemy import Column, Integer, String, ForeignKey
from sqlalchemy.orm import relationship

from database import Base


# --------------------------------
# USER TABLE
# --------------------------------

class User(Base):
    __tablename__ = "users"

    id = Column(Integer, primary_key=True, index=True)
    name = Column(String, nullable=False)
    email = Column(String, unique=True, index=True, nullable=False)
    password_hash = Column(String, nullable=False)
    role = Column(String, nullable=False)

    nurse_assignments = relationship(
        "NursePatient",
        back_populates="nurse"
    )

    guardian_assignments = relationship(
        "GuardianPatient",
        back_populates="guardian"
    )


# --------------------------------
# PATIENT TABLE
# --------------------------------

class Patient(Base):
    __tablename__ = "patients"

    id = Column(Integer, primary_key=True, index=True)
    name = Column(String, nullable=False)
    age = Column(Integer)
    gender = Column(String)
    care_notes = Column(String)

    nurse_assignments = relationship(
        "NursePatient",
        back_populates="patient"
    )

    guardian_assignments = relationship(
        "GuardianPatient",
        back_populates="patient"
    )


# --------------------------------
# NURSE-PATIENT ASSIGNMENT TABLE
# --------------------------------

class NursePatient(Base):
    __tablename__ = "nurse_patient"

    id = Column(Integer, primary_key=True, index=True)

    nurse_id = Column(
        Integer,
        ForeignKey("users.id"),
        nullable=False
    )

    patient_id = Column(
        Integer,
        ForeignKey("patients.id"),
        nullable=False
    )

    nurse = relationship(
        "User",
        back_populates="nurse_assignments"
    )

    patient = relationship(
        "Patient",
        back_populates="nurse_assignments"
    )


# --------------------------------
# GUARDIAN-PATIENT ASSIGNMENT TABLE
# --------------------------------

class GuardianPatient(Base):
    __tablename__ = "guardian_patient"

    id = Column(Integer, primary_key=True, index=True)

    guardian_id = Column(
        Integer,
        ForeignKey("users.id"),
        nullable=False
    )

    patient_id = Column(
        Integer,
        ForeignKey("patients.id"),
        nullable=False
    )

    guardian = relationship(
        "User",
        back_populates="guardian_assignments"
    )

    patient = relationship(
        "Patient",
        back_populates="guardian_assignments"
    )