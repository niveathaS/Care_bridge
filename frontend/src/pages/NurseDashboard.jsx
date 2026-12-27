import { useState } from "react";
import PatientDirectory from "../components/PatientDirectory";
import PatientRequestFeed from "../components/PatientRequestFeed";
import PatientCarePanels from "../components/PatientCarePanels";
import NoiseAlertFeed from "../components/NoiseAlertFeed";
import FaceMonitorAlertFeed from "../components/FaceMonitorAlertFeed";
import BodyMonitorAlertFeed from "../components/BodyMonitorAlertFeed";
import NurseAlertSound from "../components/NurseAlertSound";
import ThemeSwitch from "../components/ThemeSwitch";
import { useWorkspaceTheme } from "../components/useWorkspaceTheme";
import "./NurseDashboard.css";

export default function NurseDashboard({ onLogout }) {
    const [theme, setTheme] = useWorkspaceTheme();
    const [patient, setPatient] = useState(null);
    const [view, setView] = useState("open");

    function selectPatient(next) {
        setPatient(next);
        setView("open");
        if (next && window.matchMedia("(max-width: 850px)").matches) {
            requestAnimationFrame(() => document.getElementById("request-queue")?.scrollIntoView({ block: "start" }));
        }
    }

    return <div className="nurse-dashboard" data-theme={theme}>
        <header className="nurse-header">
            <div className="nurse-brand">
                <span className="nurse-logo" aria-hidden="true">
                    <svg viewBox="0 0 24 24" width="24" height="24" fill="currentColor">
                        <path d="M9 3h6v6h6v6h-6v6H9v-6H3V9h6z" />
                    </svg>
                </span>
                <div className="nurse-brand-text"><strong>CareBridge</strong><span>Nursing workspace</span></div>
            </div>
            <div className="nurse-header-right">
                <ThemeSwitch theme={theme} onChange={setTheme} />
                <button type="button" className="workspace-button" onClick={onLogout}>Sign out</button>
            </div>
        </header>
        <main className="nurse-main">
            <div className="workspace-title">
                <div><span className="workspace-eyebrow">Care coordination</span>
                    <h1>Patient requests</h1>
                    <p>Review confirmed requests and track their response status.</p>
                </div>
                <span className="development-label">Development workspace</span>
            </div>
            <div className="workspace-notice" role="note">
                <strong>Clinical use notice</strong>
                <span>This workspace uses sample records. Follow the hospital’s nurse-call and emergency procedures for urgent care.</span>
            </div>
            <div className="workspace-grid">
                <PatientDirectory selected={patient} onSelect={selectPatient} />
                <div className="workspace-content">
                    {patient && <a className="selected-care-link" href="#patient-care-details">View care details for {patient.name} ↓</a>}
                    <NurseAlertSound />
                    <NoiseAlertFeed />
                    <FaceMonitorAlertFeed />
                    <BodyMonitorAlertFeed />
                    <PatientRequestFeed patient={patient} onSelectPatient={selectPatient} view={view} onViewChange={setView} />
                    {patient ? <PatientCarePanels key={patient.id} patient={patient} /> :
                        <section id="patient-care-details" className="care-selection-prompt">
                            <span className="workspace-eyebrow">Patient workspace</span>
                            <h2>Care details</h2>
                            <p>Select a patient to view room camera status, medication records, treatment progress and the daily checklist.</p>
                        </section>}
                </div>
            </div>
            <footer className="workspace-footer">
                <span>CareBridge · Sample patient communication</span>
                <a href={patient ? "?patient=1&patient_id=" + patient.id : "?patient=1"} target="_blank" rel="noreferrer">Open patient workspace ↗</a>
                <a href={patient ? `?patient=1&mode=body&patient_id=${patient.id}` : "?patient=1&mode=body"} target="_blank" rel="noreferrer">Open breathing &amp; movement monitor ↗</a>
            </footer>
        </main>
    </div>;
}
