import { useEffect, useRef, useState } from "react";
import { apiFetch } from "./api";
import "./NurseOperations.css";

const base = "/care/nurse-operations";
const fmt = value => {
    const date = new Date(value);
    return value && Number.isFinite(date.getTime()) ? date.toLocaleString() : "Time unavailable";
};
const duration = seconds => seconds == null ? "—" : seconds < 60 ? Math.round(seconds) + " sec" : (seconds / 60).toFixed(1) + " min";
const utc = value => value ? new Date(value).toLocaleString("en-GB", { timeZone: "UTC", month: "short", day: "numeric", hour: "2-digit", minute: "2-digit" }) + " UTC" : "Unavailable";

async function get(path, options) {
    const response = await apiFetch(base + path, options);
    if (!response.ok) throw new Error(response.status === 409 ? "This record changed. Review the latest details before saving again." : "The backend could not confirm the update. Check the connection and retry.");
    return response.json();
}
function useSave(refresh) {
    const [busy, setBusy] = useState(false);
    const [message, setMessage] = useState("");
    const [error, setError] = useState("");
    const busyRef = useRef(false);
    async function save(path, payload, success) {
        if (busyRef.current) return false;
        busyRef.current = true; setBusy(true); setError(""); setMessage("");
        try {
            await get(path, { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(payload) });
            const updated = await refresh(true);
            setMessage(updated ? success : success + " The dashboard could not refresh yet.");
            return true;
        } catch (e) {
            setError(e.message || "Update could not be confirmed.");
            await refresh(true);
            return false;
        } finally { busyRef.current = false; setBusy(false); }
    }
    return { save, busy, message, error };
}
function Feedback({ state }) {
    return <>{state.error && <p className="ops-error" role="alert">{state.error}</p>}
        {state.message && <p className="ops-success" role="status">{state.message}</p>}</>;
}

export function MonitorStatus({ snapshot, patientId }) {
    const m = snapshot.monitors;
    const show = (kind, status) => {
        const err = snapshot.errors[kind + "_status"] || snapshot.errors.dashboard;
        const state = err || !status ? "Unavailable" : !status.running ? "Off" : status.configured === false ? "Configuring" :
            status.has_frame === false ? "No recent frame" : status.has_frame === true ? "Running · recent frame" : "Running · frame status unknown";
        const patient = snapshot.patients.find(p => p.id === status?.patient_id);
        return <div className="ops-status-card" key={kind}><strong>{kind === "face" ? "Facial movement" : "Breathing & movement"}</strong>
            <span className={state.includes("recent frame") && state.startsWith("Running") ? "ops-online" : ""}>{state}</span>
            {status?.running && <small>{patient?.name || status.patient || "Patient not assigned"}</small>}</div>;
    };
    const matches = status => !patientId || status?.patient_id === patientId;
    const sessions = (m?.sessions || []).filter(s => s.active && (!patientId || s.patient_id === patientId));
    return <section className="ops-panel"><span className="workspace-eyebrow">Live connections</span><h2>Monitor status</h2>
        <p>Camera and microphone observations are unvalidated. Check the patient directly.</p>
        <div className="ops-status-grid">
            {matches(m?.face) && show("face", m?.face)}
            {matches(m?.body) && show("body", m?.body)}
            <div className="ops-status-card"><strong>Live camera & microphone</strong>
                <span>{snapshot.errors.sessions || snapshot.errors.dashboard || !m ? "Unavailable" : sessions.length + " active sessions"}</span>
                {sessions.map(s => <small key={s.patient_id}>{snapshot.patients.find(p => p.id === s.patient_id)?.name || "Patient " + s.patient_id} · {s.has_frame ? "Recent frame" : "No recent frame"} · Mic {s.microphone_enabled ? "on" : "off"}</small>)}
            </div>
        </div>
        {patientId && !matches(m?.face) && !matches(m?.body) && sessions.length === 0 && <p>No monitor session assigned to this patient.</p>}
    </section>;
}

export function HospitalAnalytics({ snapshot }) {
    const report = snapshot.dailyReport;
    const available = report && !snapshot.errors.daily_report && !snapshot.errors.dashboard;
    const date = report?.start ? new Date(report.start).toLocaleDateString("en-GB", { timeZone: "UTC", day: "numeric", month: "long", year: "numeric" }) : "";
    return <section className="ops-panel daily-report" aria-label="Daily hospital report">
        <span className="workspace-eyebrow">Operational reporting</span><h2>Daily hospital report</h2>
        <p>{date ? date + " · 00:00–24:00 UTC" : "Current day · UTC"}</p>
        {!available && <p role="status">Daily report unavailable.</p>}
        <div className="ops-metrics">
            {[["Requests received", report?.received], ["Emergency requests", report?.emergencies],
                ["Resolved today", report?.resolved], ["Outstanding now", report?.outstanding],
                ["False alerts received today", report?.false_alerts],
                ["Average acknowledgement", duration(report?.average_ack_seconds), (report?.ack_samples ?? 0) + " samples"],
                ["Average resolution", duration(report?.average_resolution_seconds), (report?.resolution_samples ?? 0) + " samples"]].map(([label, value, detail]) =>
                <div className="ops-metric" key={label}><span>{label}</span><strong>{available ? value ?? "—" : "—"}</strong>
                    {detail && <small>{available ? detail : "Data unavailable"}</small>}</div>)}
        </div>
        <p>Response averages use acknowledgements and resolutions recorded today. Outstanding includes open requests from earlier days.</p>
    </section>;
}

export function ReviewPanel({ snapshot, refresh }) {
    const state = useSave(refresh);
    const [key, setKey] = useState("");
    const [version, setVersion] = useState("");
    const [reviewer, setReviewer] = useState("");
    const [outcome, setOutcome] = useState("uncertain");
    const candidates = snapshot.operations?.review_candidates || [];
    return <section className="ops-panel"><span className="workspace-eyebrow">Quality review</span><h2>Monitor alert review</h2>
        <p>Record a human review of a recent observation. False-alert totals count saved review outcomes.</p>
        <Feedback state={state} />
        <form onSubmit={async e => {
            e.preventDefault(); const item = candidates.find(c => c.kind + ":" + c.id === key);
            if (item && await state.save("/reviews", { kind: item.kind, alert_id: String(item.id), outcome, reviewer, expected_updated: version }, "Review saved.")) setKey("");
        }}>
            <label>Recent observation<select required value={key} onChange={e => {
                const value = e.target.value; const item = candidates.find(c => c.kind + ":" + c.id === value);
                setKey(value); setVersion(item?.review_updated || ""); setOutcome(item?.outcome || "uncertain");
            }}><option value="">Select observation</option>
                {candidates.map(c => <option key={c.kind + ":" + c.id} value={c.kind + ":" + c.id}>{c.name || "Unassigned"} · {c.kind} · {fmt(c.created)}{c.outcome ? " · " + c.outcome : ""}</option>)}</select></label>
            <label>Outcome<select value={outcome} onChange={e => setOutcome(e.target.value)}><option value="uncertain">Uncertain</option><option value="confirmed">Confirmed observation</option><option value="false_alert">False alert</option></select></label>
            <label>Reviewer<input required maxLength={100} value={reviewer} onChange={e => setReviewer(e.target.value)} /></label>
            <button className="workspace-button" disabled={state.busy || !!snapshot.errors.operations}>Save review</button>
        </form>
    </section>;
}

export function ActivityList({ rows }) {
    return rows?.length ? <ol className="ops-timeline">{rows.map((event, i) => <li key={event.time + ":" + i}>
        <strong>{event.description}</strong><small>{event.patient_name || "Unassigned"} · {event.source} · {fmt(event.time)}</small>
    </li>)}</ol> : <p>No recorded activity.</p>;
}

export function RecentActivity({ snapshot }) {
    return <section className="ops-panel"><span className="workspace-eyebrow">Workspace history</span><h2>Recent activity</h2>
        {snapshot.errors.operations || !snapshot.operations ? <p>Activity unavailable.</p> :
            <details><summary>Show recent recorded events</summary><ActivityList rows={snapshot.operations.recent_activity} /></details>}
    </section>;
}

export function PatientNurseContext({ patient, snapshot }) {
    const [timeline, setTimeline] = useState({ rows: null, error: "" });
    useEffect(() => {
        let active = true;
        async function load() {
            try {
                const rows = await get("/patients/" + patient.id + "/timeline");
                if (active) setTimeline({ rows, error: "" });
            } catch { if (active) setTimeline(previous => ({ ...previous, error: "Timeline updates unavailable." })); }
        }
        const initial = setTimeout(load, 0); const timer = setInterval(load, 15000);
        return () => { active = false; clearTimeout(initial); clearInterval(timer); };
    }, [patient.id]);
    return <>
        <section className="ops-panel"><span className="workspace-eyebrow">Patient information</span><h2>Care coordination</h2>
            <p>Age · {patient.age ?? "Not recorded"} | Gender · {patient.gender || "Not recorded"}</p>
            <p>{patient.care_notes || "No care coordination notes recorded."}</p>
        </section>
        <MonitorStatus snapshot={snapshot} patientId={patient.id} />
        <section className="ops-panel"><span className="workspace-eyebrow">Patient history</span><h2>Activity timeline</h2>
            {timeline.error && <p role="alert">{timeline.error}</p>}
            {timeline.rows ? <ActivityList rows={timeline.rows} /> : <p>{timeline.error || "Loading timeline..."}</p>}
        </section>
    </>;
}
