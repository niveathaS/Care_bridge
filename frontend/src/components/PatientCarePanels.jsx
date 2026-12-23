import { useEffect, useState } from "react";
import "./PatientCarePanels.css";

const medicationLabels = {
    not_recorded: "Not recorded", review_requested: "Review requested",
    reviewed_in_record: "Reviewed in hospital record",
};

function PanelIcon({ name }) {
    const paths = {
        camera: <><rect x="3" y="6" width="12" height="12" rx="2" /><path d="m15 10 6-3v10l-6-3" /></>,
        medication: <><path d="M8 20a5 5 0 0 1-4-8l8-8a5 5 0 0 1 8 8l-8 8a5 5 0 0 1-4 0Z" /><path d="m8 8 8 8" /></>,
        progress: <><rect x="5" y="5" width="14" height="16" rx="2" /><rect x="9" y="3" width="6" height="4" rx="1" /><path d="M8 14h3l2-4 2 7 2-3h2" /></>,
        checklist: <><rect x="4" y="3" width="16" height="18" rx="2" /><path d="m7 9 2 2 3-4M14 9h3m-10 7 2 2 3-4m2 2h3" /></>,
    };
    return <span className="care-panel-icon" aria-hidden="true">
        <svg viewBox="0 0 24 24" width="19" height="19" fill="none" stroke="currentColor"
            strokeWidth="1.7" strokeLinecap="round" strokeLinejoin="round">{paths[name]}</svg>
    </span>;
}

const progressLabels = {
    not_recorded: "Not recorded", not_started: "Not started",
    in_progress: "In progress", completed: "Completed",
};

function formatTime(value) {
    if (!value) return "Not recorded";
    const date = new Date(value);
    return Number.isNaN(date.getTime()) ? "Time unavailable" : date.toLocaleString();
}

async function fetchOverview(patientId, signal) {
    const response = await fetch("/care/workspace/patients/" + patientId, { signal });
    if (!response.ok) throw new Error();
    return response.json();
}

export default function PatientCarePanels({ patient }) {
    const [overview, setOverview] = useState(null);
    const [draft, setDraft] = useState("not_recorded");
    const [medicationDraft, setMedicationDraft] = useState("not_recorded");
    const [error, setError] = useState("");
    const [notice, setNotice] = useState("");
    const [busy, setBusy] = useState(false);
    const [attempt, setAttempt] = useState(0);

    useEffect(() => {
        const controller = new AbortController();
        fetchOverview(patient.id, controller.signal).then(data => {
            if (!controller.signal.aborted) {
                setOverview(data);
                setDraft(data.progress.status);
                setMedicationDraft(data.medication_review.status);
            }
        }).catch(() => {
            if (!controller.signal.aborted) setError("Patient care details could not be loaded.");
        });
        return () => controller.abort();
    }, [patient.id, attempt]);

    async function save(path, payload, success) {
        if (busy) return;
        setBusy(true);
        setError("");
        setNotice("");
        try {
            const response = await fetch("/care/workspace/patients/" + patient.id + path, {
                method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(payload),
            });
            if (response.status === 409) {
                const data = await fetchOverview(patient.id);
                setOverview(data);
                setDraft(data.progress.status);
                setMedicationDraft(data.medication_review.status);
                setError("The record changed or the day rolled over. Review the refreshed details.");
                return;
            }
            if (!response.ok) throw new Error();
            const data = await response.json();
            setOverview(data);
            if (path === "/progress") setDraft(data.progress.status);
            if (path === "/medication-review") setMedicationDraft(data.medication_review.status);
            setNotice(success);
        } catch {
            setError("The update could not be confirmed. Reload the details before trying again.");
        } finally {
            setBusy(false);
        }
    }

    function retry() {
        setError("");
        setNotice("");
        setAttempt(n => n + 1);
    }

    const itemLabels = Object.fromEntries((overview?.checklist || []).map(item => [item.id, item.label]));
    const completed = overview?.checklist.filter(item => item.completed).length || 0;

    return <section id="patient-care-details" className="patient-care-panels" aria-label="Patient care details">
        <div className="care-panel-heading">
            <div><span className="workspace-eyebrow">Patient workspace</span><h2>Care details</h2>
                <p>{patient.name} · Room {patient.room}</p></div>
            <a href="#request-queue">Back to requests ↑</a>
        </div>
        {error && <div className="care-message care-error" role="alert">{error}
            <button type="button" className="workspace-button" onClick={retry}>Reload details</button></div>}
        {notice && <p className="care-message" role="status">{notice}</p>}
        {!overview && !error && <p>Loading care details…</p>}
        <div className="care-panel-grid">
            <article className="care-panel">
                <div className="care-panel-label"><PanelIcon name="camera" /><span>Room camera</span></div>
                <span className="care-connection">Not connected</span>
                <p>No room video feed is configured. Camera availability is managed by the hospital’s approved system.</p>
            </article>
            <article className="care-panel">
                <div className="care-panel-label"><PanelIcon name="medication" /><span>Medication record</span></div>
                <span className="care-connection">Orders not connected</span>
                <p>Refer to the hospital medication record for current orders. Record the review status here after checking that record.</p>
                {overview && <>
                    <label className="care-field">Manual review status
                        <select value={medicationDraft} disabled={busy} onChange={e => { setMedicationDraft(e.target.value); setNotice(""); }}>
                            {Object.entries(medicationLabels).map(([value, label]) => <option key={value} value={value}>{label}</option>)}
                        </select>
                    </label>
                    <div className="care-panel-actions">
                        <button type="button" className="care-save" disabled={busy || medicationDraft === overview.medication_review.status}
                            onClick={() => save("/medication-review", { status: medicationDraft, version: overview.medication_review.version }, "Medication review status saved.")}>
                            Save review status
                        </button>
                    </div>
                    <small>Last recorded {formatTime(overview.medication_review.updated)}</small>
                </>}
            </article>
            <article className="care-panel">
                <div className="care-panel-label"><PanelIcon name="progress" /><span>Treatment progress</span></div>
                <p>Manual progress record for this workspace. Changes do not alter treatment orders.</p>
                {overview && <>
                    <label className="care-field">Recorded status
                        <select value={draft} disabled={busy} onChange={e => { setDraft(e.target.value); setNotice(""); }}>
                            {Object.entries(progressLabels).map(([value, label]) => <option key={value} value={value}>{label}</option>)}
                        </select>
                    </label>
                    <div className="care-panel-actions">
                        <button type="button" className="care-save" disabled={busy || draft === overview.progress.status}
                            onClick={() => save("/progress", { status: draft, version: overview.progress.version }, "Progress saved.")}>
                            {busy ? "Saving…" : "Save progress"}
                        </button>
                    </div>
                    <small>Last recorded {formatTime(overview.progress.updated)}</small>
                </>}
            </article>
            <article className="care-panel">
                <div className="care-panel-label"><PanelIcon name="checklist" /><span>Daily coordination checklist</span></div>
                <p>Manually record coordination tasks for the current UTC day.</p>
                {overview && <>
                    <div className="checklist-caption"><strong>{completed} of {overview.checklist.length} complete</strong><span>{overview.day} UTC</span></div>
                    <ul className="care-checklist">
                        {overview.checklist.map(item => <li key={item.id}>
                            <label><input type="checkbox" checked={item.completed} disabled={busy}
                                onChange={e => save("/checklist/" + item.id, {
                                    day: overview.day, completed: e.target.checked, version: item.version,
                                }, "Checklist updated.")} /><span>{item.label}</span></label>
                        </li>)}
                    </ul>
                </>}
            </article>
        </div>
        {overview && overview.events.length > 0 && <details className="care-activity">
            <summary>Recent workspace activity</summary>
            <ol>{overview.events.map(event => <li key={event.id}>
                {event.kind === "progress" ? "Progress · " + (progressLabels[event.value] || event.value)
                    : event.kind === "medication_review" ? "Medication review · " + (medicationLabels[event.value] || event.value)
                    : (itemLabels[event.item] || event.item) + " · " + event.value} · {formatTime(event.time)}
            </li>)}</ol>
        </details>}
    </section>;
}
