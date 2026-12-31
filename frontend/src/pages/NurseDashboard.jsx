import { useEffect, useState } from "react";
import PatientDirectory from "../components/PatientDirectory";
import NurseAlertQueue from "../components/NurseAlertQueue";
import PatientCarePanels from "../components/PatientCarePanels";
import NurseAlertSound from "../components/NurseAlertSound";
import ThemeSwitch from "../components/ThemeSwitch";
import { useWorkspaceTheme } from "../components/useWorkspaceTheme";
import { useNurseDashboard } from "../components/useNurseDashboard";
import { MonitorStatus, HospitalAnalytics, PatientNurseContext } from "../components/NurseOperations";
import "./NurseDashboard.css";

function selectedIdFromUrl() {
    const id = Number(new URLSearchParams(window.location.search).get("nurse_patient"));
    return Number.isSafeInteger(id) && id > 0 ? id : null;
}

export default function NurseDashboard({ onLogout }) {
    const [theme, setTheme] = useWorkspaceTheme();
    const [patientId, setPatientId] = useState(selectedIdFromUrl);
    const { snapshot, refresh } = useNurseDashboard();
    useEffect(() => {
        function onPopState() { setPatientId(selectedIdFromUrl()); window.scrollTo(0, 0); }
        window.addEventListener("popstate", onPopState);
        return () => window.removeEventListener("popstate", onPopState);
    }, []);
    function selectPatient(patient) {
        const url = new URL(window.location.href);
        if (patient) url.searchParams.set("nurse_patient", String(patient.id));
        else url.searchParams.delete("nurse_patient");
        window.history.pushState({}, "", url);
        setPatientId(patient?.id || null);
        window.scrollTo(0, 0);
    }
    const selected = snapshot.patients.find(p => p.id === patientId);
    return <div className="nurse-dashboard" data-theme={theme}>
        <header className="nurse-header">
            <div className="nurse-brand"><img className="nurse-logo" src="/images/carebridge-brand-mark.png" alt="" />
                <div className="nurse-brand-text"><strong>CareBridge</strong><span>Nursing workspace</span></div></div>
            <div className="nurse-header-right"><ThemeSwitch theme={theme} onChange={setTheme} />
                <button className="workspace-button" onClick={onLogout}>Sign out</button></div>
        </header>
        <main className="nurse-main">
            {patientId && <button className="workspace-button nurse-back" onClick={() => selectPatient(null)}>Back to all patients</button>}
            <div className="workspace-title"><div><span className="workspace-eyebrow">{patientId ? "Patient workspace" : "Care coordination"}</span>
                <h1>{selected?.name || (patientId ? "Patient details" : "Nurse workspace")}</h1>
                <p>{selected ? "Room " + (selected.room || "Not assigned") : patientId ? "Selected patient record" : "Live coordination, operational reporting and patient activity."}</p></div>
                <span className="development-label">Development workspace</span></div>
            <div className="workspace-notice" role="note"><strong>Clinical use notice</strong>
                <span>Prototype records and observations. Follow the hospital nurse-call and emergency procedures for urgent care.</span></div>
            <NurseAlertSound />
            {snapshot.errors.dashboard && <div className="workspace-notice backend-unavailable" role="alert">
                <strong>Backend connection unavailable</strong>
                <span>Dashboard data could not be loaded. Confirm FastAPI is running, then retry.</span>
                <button className="workspace-button" onClick={() => refresh(true)}>Retry connection</button>
            </div>}
            {patientId && (snapshot.errors.dashboard || snapshot.errors.patients) && <p role="alert" className="nurse-queue-error">Patient updates are unavailable. Displayed details may be out of date.</p>}
            {patientId ? selected ? <div className="ops-stack" key={selected.id}>
                <NurseAlertQueue snapshot={snapshot} refresh={refresh} patientId={selected.id} />
                <PatientCarePanels patient={selected} snapshot={snapshot} />
                <PatientNurseContext patient={selected} snapshot={snapshot} />
            </div> : <p role="status">{snapshot.errors.patients ? "Patient directory unavailable." : snapshot.loaded ? "Patient record not found." : "Loading patient details..."}</p> :
                <div className="workspace-grid nurse-workspace-grid">
                    <PatientDirectory snapshot={snapshot} onSelect={selectPatient} />
                    <div className="workspace-content ops-stack">
                        <NurseAlertQueue snapshot={snapshot} refresh={refresh} />
                        <HospitalAnalytics snapshot={snapshot} />
                        <MonitorStatus snapshot={snapshot} />
                    </div>
                </div>}
            {!patientId && <footer className="workspace-footer"><span>CareBridge · Nursing workspace</span></footer>}
        </main>
    </div>;
}
