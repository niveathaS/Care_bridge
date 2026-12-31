import { useEffect, useState } from "react";
import PatientDirectory from "../components/PatientDirectory";
import NurseAlertQueue from "../components/NurseAlertQueue";
import PatientRequestFeed from "../components/PatientRequestFeed";
import PatientCarePanels from "../components/PatientCarePanels";
import NoiseAlertFeed from "../components/NoiseAlertFeed";
import FaceMonitorAlertFeed from "../components/FaceMonitorAlertFeed";
import BodyMonitorAlertFeed from "../components/BodyMonitorAlertFeed";
import NurseAlertSound from "../components/NurseAlertSound";
import ThemeSwitch from "../components/ThemeSwitch";
import { useWorkspaceTheme } from "../components/useWorkspaceTheme";
import "./NurseDashboard.css";

function selectedIdFromUrl() {
    const id = Number(new URLSearchParams(window.location.search).get("nurse_patient"));
    return Number.isSafeInteger(id) && id > 0 ? id : null;
}

export default function NurseDashboard({ onLogout }) {
    const [theme, setTheme] = useWorkspaceTheme();
    const [patientId, setPatientId] = useState(selectedIdFromUrl);
    const [patient, setPatient] = useState(null);
    const [patientError, setPatientError] = useState("");
    const [view, setView] = useState("open");

    useEffect(() => {
        function onPopState() {
            const id = selectedIdFromUrl();
            setPatientId(id);
            setPatient(previous => previous?.id === id ? previous : null);
            setPatientError("");
            setView("open");
            window.scrollTo(0, 0);
        }
        window.addEventListener("popstate", onPopState);
        return () => window.removeEventListener("popstate", onPopState);
    }, []);

    useEffect(() => {
        if (!patientId || patient?.id === patientId) return undefined;
        const controller = new AbortController();
        fetch("/care/patients", { signal: controller.signal }).then(response => {
            if (!response.ok) throw new Error();
            return response.json();
        }).then(rows => {
            if (controller.signal.aborted) return;
            const match = rows.find(row => row.id === patientId);
            if (match) setPatient(match);
            else setPatientError("Patient record not found.");
        }).catch(() => {
            if (!controller.signal.aborted) setPatientError("Patient details could not be loaded.");
        });
        return () => controller.abort();
    }, [patientId, patient]);

    function selectPatient(next) {
        const id = next?.id || null;
        const url = new URL(window.location.href);
        if (id) url.searchParams.set("nurse_patient", String(id));
        else url.searchParams.delete("nurse_patient");
        window.history.pushState({}, "", url);
        setPatient(next);
        setPatientId(id);
        setPatientError("");
        setView("open");
        window.scrollTo(0, 0);
    }

    const selected = patientId && patient?.id === patientId ? patient : null;

    return <div className="nurse-dashboard" data-theme={theme}>
        <header className="nurse-header">
            <div className="nurse-brand">
                <img className="nurse-logo" src="/images/carebridge-brand-mark.png" alt="" aria-hidden="true" />
                <div className="nurse-brand-text"><strong>CareBridge</strong><span>Nursing workspace</span></div>
            </div>
            <div className="nurse-header-right">
                <ThemeSwitch theme={theme} onChange={setTheme} />
                <button type="button" className="workspace-button" onClick={onLogout}>Sign out</button>
            </div>
        </header>
        <main className="nurse-main">
            {patientId && <button type="button" className="workspace-button nurse-back" onClick={() => selectPatient(null)}>← Patient directory</button>}
            <div className="workspace-title">
                <div><span className="workspace-eyebrow">{patientId ? "Patient workspace" : "Care coordination"}</span>
                    <h1>{selected ? selected.name : patientId ? "Patient details" : "Nurse alert queue"}</h1>
                    <p>{selected ? `Room ${selected.room || "Not assigned"}${selected.age == null ? "" : ` · Age ${selected.age}`}` : patientId ? "Selected patient record" : "Review open alerts across patients and track their response status."}</p>
                </div>
                {!patientId && <span className="development-label">Development workspace</span>}
            </div>
            <div className="workspace-notice" role="note">
                <strong>Clinical use notice</strong>
                <span>This workspace uses sample records. Follow the hospital’s nurse-call and emergency procedures for urgent care.</span>
            </div>
            <NurseAlertSound />
            {patientId && !selected ? <p role="status">{patientError || "Loading patient details…"}</p> :
                selected ? <div className="nurse-patient-page">
                    <div className="workspace-content">
                        <PatientCarePanels key={selected.id} patient={selected} />
                        <NoiseAlertFeed patientId={selected.id} />
                        <FaceMonitorAlertFeed patientId={selected.id} />
                        <BodyMonitorAlertFeed patientId={selected.id} />
                        <PatientRequestFeed key={selected.id} patient={selected} onSelectPatient={selectPatient} view={view} onViewChange={setView} />
                    </div>
                </div> : <div className="workspace-grid">
                    <PatientDirectory selected={null} onSelect={selectPatient} />
                    <div className="workspace-content"><NurseAlertQueue /></div>
                </div>}
            {!patientId && <footer className="workspace-footer">
                <span>CareBridge · Sample patient communication</span>
                <a href="?patient=1" target="_blank" rel="noreferrer">Open patient workspace ↗</a>
                <a href="?patient=1&mode=body" target="_blank" rel="noreferrer">Open breathing &amp; movement monitor ↗</a>
            </footer>}
        </main>
    </div>;
}