import PatientRequestFeed from '../components/PatientRequestFeed';

import { useState } from "react";
import "./NurseDashboard.css";
import "./NurseWorkspace.css";
import "./WorkspaceThemes.css";
import "./PortalIllustrations.css";
import ThemeSwitch from "../components/ThemeSwitch";
import { useWorkspaceTheme } from "../components/useWorkspaceTheme";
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
        name: "Ramesh Raj",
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
    const [theme, setTheme] = useWorkspaceTheme();
    const [selectedPatient, setSelectedPatient] = useState(patients[0]);

    const [treatmentStatus, setTreatmentStatus] =
        useState("In Progress");

    const [requestRefresh, setRequestRefresh] = useState(0);

    const handlePatientSelect = (patient) => {
        setSelectedPatient(patient);
        setTreatmentStatus("In Progress");
    };

    const handleRequestSent = () => setRequestRefresh(previous => previous + 1);

    return (
        <div className="nurse-dashboard" data-theme={theme}>

            {/* HEADER */}
            <header className="nurse-header">
                <div className="nurse-brand">
                    <span className="nurse-logo" aria-hidden="true">
                        <svg viewBox="0 0 24 24" width="24" height="24" fill="currentColor">
                            <path d="M9 3h6v6h6v6h-6v6H9v-6H3V9h6z" />
                        </svg>
                    </span>
                    <div className="nurse-brand-text">
                        <strong>CareBridge</strong>
                        <span>Clinical workspace</span>
                    </div>
                </div>

                <div className="nurse-header-right">
                    <span className="workspace-role">Nurse portal</span>
                    <ThemeSwitch theme={theme} onChange={setTheme} />
                    <button type="button" onClick={onLogout}>Sign out</button>
                </div>
            </header>

            <main className="nurse-main">
                {/* WORKSPACE OVERVIEW */}
                <section className="nurse-welcome">
                    <div>
                        <span className="workspace-eyebrow">Nursing workspace</span>
                        <h1>Patient care overview</h1>
                        <p>Review communication requests and patient information.</p>
                    </div>
                    <nav className="workspace-nav" aria-label="Workspace sections">
                        <a href="#patient-requests">Requests</a>
                        <a href="#assigned-patients">Patients</a>
                    </nav>
                </section>

                <div id="patient-requests"><PatientRequestFeed key={requestRefresh} /></div>

                <div className="nurse-layout" id="assigned-patients">

                    {/* ASSIGNED PATIENTS */}
                    <aside className="nurse-patient-list">
                        <h2>Assigned Patients</h2>
                        <p>Sample patient list · Select a profile.</p>

                        {patients.map((patient) => (
                            <button
                                key={patient.id}
                                className={`patient-list-item ${selectedPatient.id === patient.id
                                        ? "selected"
                                        : ""
                                    }`}
                                type="button"
                                aria-pressed={selectedPatient.id === patient.id}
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
                                    Not connected
                                </span>
                            </div>

                            <div className="webcam-placeholder">
                                <div className="camera-icon" aria-hidden="true">
                                    <svg viewBox="0 0 24 24" width="26" height="26" fill="none" stroke="currentColor" strokeWidth="1.7" strokeLinecap="round" strokeLinejoin="round">
                                        <rect x="2" y="6" width="14" height="12" rx="2" />
                                        <path d="m16 10 6-3v10l-6-3" />
                                    </svg>
                                </div>
                                <h3>Patient room camera</h3>
                                <p>Camera feed is not configured for this workspace.</p>
                            </div>
                        </section>

                        {/* PATIENT COMMUNICATION BOARD */}
                        <CommunicationBoard
                            key={selectedPatient.id}
                            patientId={selectedPatient.id}
                            onRequestSent={handleRequestSent}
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

                            <section className="nurse-section">
                                <h2>Request activity</h2>
                                <p>Confirmed patient requests are listed in the shared request feed.</p>
                                <a className="request-activity-link" href="#patient-requests">View patient requests ↑</a>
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
