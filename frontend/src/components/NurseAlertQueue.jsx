import { useMemo, useRef, useState } from "react";
import { apiFetch } from "./api";
import { buildNurseQueue } from "./nurseQueueOrder";
import NeedIcon from "./NeedIcon";
import "./NurseAlertQueue.css";

const sourceFor = { request: "requests", face: "face", body: "body", noise: "noise" };
const sourceLabels = { request: "Patient request", face: "Face monitor", body: "Breathing & movement", noise: "Microphone" };
const initialFilters = { patient: "", room: "", source: "", priority: "", status: "" };

function displayTime(value) {
    const date = new Date(value);
    return value && Number.isFinite(date.getTime()) ? date.toLocaleString() : "Time unavailable";
}

function waiting(value) {
    const stamp = Date.parse(value);
    if (!Number.isFinite(stamp)) return "Waiting time unavailable";
    const minutes = Math.max(0, Math.floor((Date.now() - stamp) / 60000));
    return minutes < 1 ? "Under 1 min" : minutes < 60 ? minutes + " min" : Math.floor(minutes / 60) + " hr " + minutes % 60 + " min";
}

function MonitorSummaries({ snapshot, patientId }) {
    const sections = [
        ["noise", "Audio monitoring", "Microphone level alerts", "Room noise can affect audio observations.", "microphone"],
        ["face", "Patient observations", "Face monitor alerts", "Camera observations are unvalidated. Check the patient directly.", "face"],
        ["body", "Patient observations", "Breathing & movement alerts", "Camera observations are unvalidated. Check the patient directly.", "body"],
    ];
    return <div className="nurse-monitor-summaries">
        {sections.map(([key, eyebrow, title, description, label]) => {
            const available = snapshot.loaded && !snapshot.errors[key];
            const rows = snapshot.data[key].filter(row => patientId === null || row.patient_id === patientId);
            const count = rows.filter(row => !row.acknowledged && !row.resolved_at).length;
            return <section className="nurse-monitor-summary" key={key}>
                <div className="nurse-monitor-summary-heading"><div><span className="workspace-eyebrow">{eyebrow}</span><h2>{title}</h2></div>
                    <span>{available ? count + " unacknowledged" : "Unavailable"}</span></div>
                <p>{description}</p>
                {available && count === 0 && <p>No {label} alerts recorded.</p>}
                {snapshot.errors[key] && <p role="status">Updates unavailable.</p>}
            </section>;
        })}
    </div>;
}

export default function NurseAlertQueue({ snapshot, refresh, patientId = null }) {
    const [filters, setFilters] = useState(initialFilters);
    const [busy, setBusy] = useState(null);
    const [confirming, setConfirming] = useState(null);
    const [error, setError] = useState("");
    const [histories, setHistories] = useState({});
    const changing = useRef(false);
    const queue = useMemo(() => buildNurseQueue(snapshot.data).filter(item =>
        patientId === null || item.row.patient_id === patientId), [snapshot.data, patientId]);
    const visible = queue.filter(item =>
        (!filters.patient || item.patient.toLowerCase().includes(filters.patient.toLowerCase().trim())) &&
        (!filters.room || item.room.toLowerCase().includes(filters.room.toLowerCase().trim())) &&
        (!filters.source || item.kind === filters.source) &&
        (!filters.priority || (filters.priority === "emergency" ? item.emergency : !item.emergency)) &&
        (!filters.status || item.status === filters.status));
    const hiddenEmergencies = queue.filter(item => item.emergency && !visible.some(v => v.key === item.key)).length;
    const failed = ["requests", "face", "body", "noise"].filter(key => snapshot.errors[key]);
    function change(name, value) { setFilters(previous => ({ ...previous, [name]: value })); }
    async function history(id) {
        if (histories[id]) { setHistories(previous => { const next = { ...previous }; delete next[id]; return next; }); return; }
        try {
            const response = await apiFetch("/care/requests/" + encodeURIComponent(id) + "/history");
            if (!response.ok) throw new Error();
            const rows = await response.json();
            setHistories(previous => ({ ...previous, [id]: rows }));
        } catch { setError("Request history could not be loaded."); }
    }
    async function advance(item) {
        if (changing.current || snapshot.errors[sourceFor[item.kind]]) return;
        changing.current = true; setBusy(item.key); setError("");
        const id = encodeURIComponent(item.row.id);
        let url, body;
        if (item.kind === "request") {
            url = "/care/requests/" + id + "/transition";
            body = { version: item.row.version, status: item.status === "pending" ? "acknowledged" : "resolved" };
        } else {
            url = item.kind === "noise" ? "/care/noise-alerts/" + id : "/care/" + item.kind + "-monitor/alerts/" + id;
            url += item.status === "acknowledged" ? "/resolve" : "/acknowledge";
            body = item.kind === "noise" && item.status === "pending" ? { acknowledged: true } : {};
        }
        try {
            const response = await apiFetch(url, { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body) });
            if (!response.ok) throw new Error(response.status === 409 ? "This item changed. Review the refreshed queue." : "Update could not be confirmed.");
            await response.json();
            if (item.emergency || item.kind === "face" || item.kind === "body") {
                window.dispatchEvent(new CustomEvent("carebridge-alert-acknowledged", {
                    detail: { kind: item.emergency ? "help" : item.kind, id: String(item.row.id) }
                }));
            }
        } catch (e) { setError(e.message || "Update could not be confirmed."); }
        finally { setConfirming(null); setBusy(null); changing.current = false; await refresh(true); }
    }
    return <div className="nurse-alert-area"><MonitorSummaries snapshot={snapshot} patientId={patientId} />
        {!patientId && <div className="nurse-request-totals" aria-label="Patient request counts">
            <div className="nurse-request-total emergency"><span>Pending emergencies</span><strong>{snapshot.loaded && !snapshot.errors.requests ? snapshot.data.requests.filter(r => r.need === "help" && r.status === "pending").length : "—"}</strong></div>
            <div className="nurse-request-total pending"><span>Pending requests</span><strong>{snapshot.loaded && !snapshot.errors.requests ? snapshot.data.requests.filter(r => r.status === "pending").length : "—"}</strong></div>
            <div className="nurse-request-total acknowledged"><span>Acknowledged</span><strong>{snapshot.loaded && !snapshot.errors.requests ? snapshot.data.requests.filter(r => r.status === "acknowledged").length : "—"}</strong></div>
        </div>}
        <section className="nurse-alert-queue" aria-label="Live alert queue">
        <div className="nurse-queue-heading">
            <div><span className="workspace-eyebrow">Live coordination</span><h2>{patientId ? "Patient request and alert queue" : "Request and alert queue"}</h2>
                <p>Emergency requests first, then the oldest open items.</p></div>
            <button className="workspace-button" onClick={() => refresh(true)} disabled={!!busy}>Refresh</button>
        </div>
        <div className="queue-filters">
            {!patientId && <><label>Patient<input value={filters.patient} onChange={e => change("patient", e.target.value)} placeholder="Name" /></label>
            <label>Room<input value={filters.room} onChange={e => change("room", e.target.value)} placeholder="Room" /></label></>}
            <label>Source<select value={filters.source} onChange={e => change("source", e.target.value)}>
                <option value="">All sources</option>{Object.entries(sourceLabels).map(([key, label]) => <option key={key} value={key}>{label}</option>)}</select></label>
            <label>Priority<select value={filters.priority} onChange={e => change("priority", e.target.value)}>
                <option value="">All priorities</option><option value="emergency">Emergency</option><option value="other">Other open items</option></select></label>
            <label>Status<select value={filters.status} onChange={e => change("status", e.target.value)}>
                <option value="">All open statuses</option><option value="pending">Pending</option><option value="acknowledged">Acknowledged</option></select></label>
            <button className="workspace-button" onClick={() => setFilters(initialFilters)}>Clear filters</button>
        </div>
        <div className="nurse-queue-counts"><span>{visible.length} visible</span><span>{queue.length} open</span>
            <span>{snapshot.updated ? "Snapshot " + displayTime(snapshot.updated) : "Connecting"}</span></div>
        {hiddenEmergencies > 0 && <p role="alert" className="queue-warning">{hiddenEmergencies} emergency request(s) hidden by filters. <button className="workspace-button" onClick={() => setFilters(initialFilters)}>Show all</button></p>}
        {failed.length > 0 && <p role="alert" className="nurse-queue-error">Updates unavailable for {failed.join(", ")}. Previously loaded items may be out of date.</p>}
        {error && <p role="alert" className="nurse-queue-error">{error}</p>}
        {!snapshot.loaded && <p role="status">Loading alerts...</p>}
        {snapshot.loaded && !visible.length && !failed.length && <div className="nurse-queue-empty"><strong>No matching open items</strong><p>New alerts appear automatically.</p></div>}
        <div className="nurse-queue-list">{visible.map(item => {
            return <article key={item.key} className={"nurse-queue-item " + (item.emergency ? "is-emergency" : item.kind === "request" ? "queue-" + (item.row.need === "discomfort" || item.row.need === "reposition" ? "comfort" : "basic") : "queue-observation")}>
                <div className="nurse-queue-item-top">
                    <div className="nurse-queue-title">{item.kind === "request" && <NeedIcon name={item.row.need} className="nurse-queue-icon" />}
                        <div>{item.kind !== "request" && <span className="nurse-queue-type">{sourceLabels[item.kind]}</span>}<h3>{item.title}</h3></div></div>
                    <span className="nurse-queue-status">{item.status === "acknowledged" ? "Acknowledged" : "Pending"}</span>
                </div>
                <p className="nurse-queue-patient"><strong>{item.patient}</strong> · {item.room}</p>
                <div className="nurse-queue-meta"><span>{item.kind === "request" ? "Request #" + item.row.id + " · Received" : sourceLabels[item.kind] + " · Received"}</span><time dateTime={item.created}>{displayTime(item.created)}</time><span>Waiting {waiting(item.created)}</span>
                    {item.kind !== "request" && <span>Unvalidated observation - {item.detail}</span>}</div>
                {confirming === item.key ? <div className="nurse-queue-confirm"><p>Confirm this item has been addressed.</p>
                    <button className="workspace-button" disabled={!!busy || !!snapshot.errors[sourceFor[item.kind]]} onClick={() => advance(item)}>Confirm resolution</button>
                    <button className="workspace-button" onClick={() => setConfirming(null)}>Cancel</button></div> :
                    <div className="nurse-queue-actions">
                        {item.kind === "request" && <button className="workspace-button" onClick={() => history(item.row.id)} aria-expanded={!!histories[item.row.id]}>{histories[item.row.id] ? "Hide history" : "History"}</button>}
                        <button className="workspace-button queue-primary" disabled={!!busy || !!snapshot.errors[sourceFor[item.kind]]}
                            onClick={() => item.status === "acknowledged" ? setConfirming(item.key) : advance(item)}>
                            {busy === item.key ? "Saving..." : item.status === "acknowledged" ? "Resolve" : "Acknowledge"}</button>
                    </div>}
                {item.kind === "request" && histories[item.row.id] && <ol className="nurse-queue-history">
                    {histories[item.row.id].map(event => <li key={event.id}>{event.status} - {displayTime(event.time)}</li>)}</ol>}
            </article>;
        })}</div>
        </section>
    </div>;
}
