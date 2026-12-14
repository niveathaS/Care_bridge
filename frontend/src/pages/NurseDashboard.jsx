
import React, { useState } from "react";
import "./NurseDashboard.css";
import CommunicationBoard from "../components/CommunicationBoard";

const patients = [
    {
        id: 1,
        name: "Arun Kumar",
        age: 65,
        room: "204",
        bloodGroup: "O+",
        condition: "Under Observation",
        history: "Hypertension",
    },
    {
        id: 2,
        name: "Priya Sharma",
        age: 58,
        room: "205",
        bloodGroup: "A+",
        condition: "Stable",
        history: "Diabetes",
    },
    {
        id: 3,
        name: "Ramesh Kumar",
        age: 72,
        room: "206",
        bloodGroup: "B+",
        condition: "Under Treatment",
        history: "Cardiac History",
    },
    {
        id: 4,
        name: "Lakshmi Devi",
        age: 60,
        room: "207",
        bloodGroup: "O-",
        condition: "Stable",
        history: "Hypertension",
    },
    {
        id: 5,
        name: "Suresh Raj",
        age: 68,
        room: "208",
        bloodGroup: "AB+",
        condition: "Under Observation",
        history: "Respiratory History",
    },
];

function NurseDashboard({ onLogout }) {
    const [selectedPatient, setSelectedPatient] = useState(patients[0]);

    const [treatmentStatus, setTreatmentStatus] =
        useState("In Progress");

    const [communicationRequests, setCommunicationRequests] =
        useState([]);

    // Select a patient
    const handlePatientSelect = (patient) => {
        setSelectedPatient(patient);
        setTreatmentStatus("In Progress");
    };

    // Receive a confirmed patient communication request
    const handleCommunicationRequest = (request) => {
        setCommunicationRequests((previous) => [
            {
                ...request,
                requestKey: `${request.patientId}-${Date.now()}`,
                status: "Pending",
            },
            ...previous,
        ]);
    };

    // Mark a request as handled
    const handleRequestHandled = (requestKey) => {
        setCommunicationRequests((previous) =>
            previous.map((request) =>
                request.requestKey === requestKey
                    ? { ...request, status: "Handled" }
                    : request
            )
        );
    };

    // Show only the selected patient's requests
    const patientRequests = communicationRequests.filter(
        (request) => request.patientId === selectedPatient.id
    );

    return (
        <div className="nurse-dashboard">

            {/* HEADER */}
            <header className="nurse-header">
                <div className="nurse-brand">
                    <span className="nurse-logo">✚</span>
                    <h2>CAREBRIDGE</h2>
                </div>

                <div className="nurse-header-right">
                    <span>Nurse Portal</span>
                    <button onClick={onLogout}>Logout</button>
                </div>
            </header>

            <main className="nurse-main">

                {/* WELCOME */}
                <section className="nurse-welcome">
                    <h1>Welcome!</h1>
                    <p>
                        Manage your patients and monitor their care.
                    </p>
                </section>

                <div className="nurse-layout">

                    {/* ASSIGNED PATIENTS */}
                    <aside className="nurse-patient-list">
                        <h2>Assigned Patients</h2>
                        <p>Select a patient to view details.</p>

                        {patients.map((patient) => (
                            <button
                                key={patient.id}
                                className={`patient-list-item ${selectedPatient.id === patient.id
                                        ? "selected"
                                        : ""
                                    }`}
                                onClick={() =>
                                    handlePatientSelect(patient)
                                }
                            >
                                <div className="patient-avatar">
                                    {patient.name.charAt(0)}
                                </div>

                                <div className="patient-list-info">
                                    <strong>{patient.name}</strong>
                                    <span>Room {patient.room}</span>
                                </div>
                            </button>
                        ))}
                    </aside>

                    {/* PATIENT DETAILS */}
                    <div className="nurse-content">

                        {/* PATIENT PROFILE */}
                        <section className="nurse-section">
                            <div className="nurse-section-heading">
                                <h2>Patient Profile</h2>

                                <span className="nurse-status">
                                    {selectedPatient.condition}
                                </span>
                            </div>

                            <h3>{selectedPatient.name}</h3>

                            <div className="nurse-patient-details">
                                <p>
                                    Age: {selectedPatient.age} years
                                </p>
                                <p>
                                    Room: {selectedPatient.room}
                                </p>
                                <p>
                                    Blood Group: {selectedPatient.bloodGroup}
                                </p>
                                <p>
                                    Medical History: {selectedPatient.history}
                                </p>
                            </div>
                        </section>

                        {/* PATIENT WEBCAM */}
                        <section className="nurse-section webcam-section">
                            <div className="nurse-section-heading">
                                <h2>Patient Webcam</h2>

                                <span className="camera-label">
                                    <span className="camera-dot"></span>
                                    Camera Preview
                                </span>
                            </div>

                            <div className="webcam-placeholder">
                                <div className="camera-icon">📹</div>

                                <h3>Patient Room Camera</h3>

                                <p>
                                    Camera stream for {selectedPatient.name}
                                </p>

                                <span>
                                    Patient camera connection will be
                                    configured during backend integration.
                                </span>
                            </div>
                        </section>

                        {/* PATIENT COMMUNICATION BOARD */}
                        <CommunicationBoard
                            patientId={selectedPatient.id}
                            onRequest={handleCommunicationRequest}
                        />

                        {/* TREATMENT AND MEDICATION */}
                        <div className="nurse-grid">

                            {/* ONGOING TREATMENT */}
                            <section className="nurse-section">
                                <h2>Ongoing Treatment</h2>

                                <p>
                                    Update the patient's treatment progress.
                                </p>

                                <label>Treatment Status</label>

                                <select
                                    value={treatmentStatus}
                                    onChange={(e) =>
                                        setTreatmentStatus(e.target.value)
                                    }
                                >
                                    <option>Not Started</option>
                                    <option>In Progress</option>
                                    <option>Completed</option>
                                </select>
                            </section>

                            {/* MEDICATION */}
                            <section className="nurse-section">
                                <h2>Medication Schedule</h2>

                                <p>
                                    Prescribed medication and dosage
                                    information.
                                </p>

                                <span className="nurse-info">
                                    Medication details will appear here.
                                </span>
                            </section>

                            {/* EMERGENCY ALERTS AND REQUESTS */}
                            <section className="nurse-section">
                                <h2>Emergency Alerts & Requests</h2>

                                <p>
                                    Communication requests from{" "}
                                    <strong>{selectedPatient.name}</strong>
                                </p>

                                {patientRequests.length === 0 ? (
                                    <div className="no-requests">
                                        <span>✓</span>
                                        <p>
                                            No communication requests yet.
                                        </p>
                                    </div>
                                ) : (
                                    <div className="communication-alert-list">
                                        {patientRequests.map((request) => (
                                            <div
                                                className="communication-alert"
                                                key={request.requestKey}
                                            >
                                                <div>
                                                    <strong>
                                                        {request.message}
                                                    </strong>

                                                    <p>
                                                        Room{" "}
                                                        {selectedPatient.room}
                                                    </p>

                                                    <small>
                                                        {new Date(
                                                            request.createdAt
                                                        ).toLocaleTimeString()}
                                                    </small>
                                                </div>

                                                {request.status === "Pending" ? (
                                                    <button
                                                        type="button"
                                                        onClick={() =>
                                                            handleRequestHandled(
                                                                request.requestKey
                                                            )
                                                        }
                                                    >
                                                        Mark Handled
                                                    </button>
                                                ) : (
                                                    <span className="handled-label">
                                                        Handled
                                                    </span>
                                                )}
                                            </div>
                                        ))}
                                    </div>
                                )}
                            </section>

                            {/* DAILY CARE ACTIVITIES */}
                            <section className="nurse-section">
                                <h2>Daily Care Activities</h2>

                                <ul className="care-activities">
                                    <li>Patient comfort check</li>
                                    <li>Medication administration</li>
                                    <li>Routine patient observation</li>
                                    <li>Update treatment records</li>
                                </ul>
                            </section>

                        </div>
                    </div>
                </div>
            </main>
        </div>
    );
}

export default NurseDashboard;
