import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import "./PatientRequestFeed.css";

import { needById } from "./communicationNeeds";
import NeedIcon from "./NeedIcon";

const statuses = { pending: "Pending", acknowledged: "Acknowledged", resolved: "Resolved" };

function formatTime(value) {
    const date = new Date(value);
    return Number.isNaN(date.getTime()) ? "Time unavailable" : date.toLocaleString();
}

export default function PatientRequestFeed() {
    const [rows, setRows] = useState([]);
    const [connectionError, setConnectionError] = useState("");
    const [actionError, setActionError] = useState("");
    const [status, setStatus] = useState("open");
    const [patient, setPatient] = useState("all");
    const [history, setHistory] = useState({});
    const [busy, setBusy] = useState(null);
    const [loaded, setLoaded] = useState(false);
    const fetching = useRef(false);

    const refresh = useCallback(async () => {
        if (fetching.current) return;
        fetching.current = true;
        try {
            const response = await fetch("/care/requests");
            if (!response.ok) throw new Error();
            setRows(await response.json());
            setLoaded(true);
            setConnectionError("");
        } catch {
            setConnectionError("Request feed unavailable. Check the backend.");
        } finally {
            fetching.current = false;
        }
    }, []);

    useEffect(() => {
        const initial = setTimeout(refresh, 0);
        const timer = setInterval(refresh, 2000);
        return () => { clearTimeout(initial); clearInterval(timer); };
    }, [refresh]);

    const patients = useMemo(() => {
        const unique = new Map();
        rows.forEach(row => unique.set(String(row.patient_id), { id: String(row.patient_id), name: row.name, room: row.room }));
        return [...unique.values()].sort((a, b) => a.name.localeCompare(b.name));
    }, [rows]);

    const visible = rows.filter(row =>
        (patient === "all" || String(row.patient_id) === patient) &&
        (status === "all" || (status === "open" ? row.status !== "resolved" : row.status === status))
    ).sort((a, b) => Number(b.need === "help" && b.status === "pending") -
        Number(a.need === "help" && a.status === "pending") || new Date(b.created) - new Date(a.created));

    const hiddenEmergencies = rows.filter(row =>
        row.need === "help" && row.status === "pending" && !visible.some(item => item.id === row.id)
    ).length;

    async function advance(row) {
        if (busy !== null) return;
        setBusy(row.id);
        setActionError("");
        try {
            const response = await fetch("/care/requests/" + row.id + "/transition", {
                method: "POST", headers: { "Content-Type": "application/json" },
                body: JSON.stringify({ version: row.version, status: row.status === "pending" ? "acknowledged" : "resolved" }),
            });
            if (!response.ok) throw new Error();
            const updated = await response.json();
            setRows(previous => previous.map(item => item.id === updated.id ? updated : item));
            setHistory(previous => { const next = { ...previous }; delete next[row.id]; return next; });
            await refresh();
        } catch {
            setActionError("Could not update the request. Refresh and try again.");
            await refresh();
        } finally {
            setBusy(null);
        }
    }

    async function toggleHistory(id) {
        if (history[id]) {
            setHistory(previous => { const next = { ...previous }; delete next[id]; return next; });
            return;
        }
        try {
            const response = await fetch("/care/requests/" + id + "/history");
            if (!response.ok) throw new Error();
            const events = await response.json();
            setHistory(previous => ({ ...previous, [id]: events }));
        } catch {
            setActionError("Could not load request history.");
        }
    }

    return <section className="nurse-section request-feed" aria-label="Patient communication notifications">
        <div className="request-feed-heading">
            <div><span className="workspace-eyebrow">Communication</span><h2>Patient requests</h2><p>Review confirmed requests from patients.</p></div>
            <span className="request-count">{rows.filter(row => row.status === "pending").length} pending</span>
        </div>
        <div className="request-filters">
            <label>Patient
                <select value={patient} onChange={event => setPatient(event.target.value)}>
                    <option value="all">All patients</option>
                    {patients.map(p => <option key={p.id} value={p.id}>{p.name} · Room {p.room}</option>)}
                </select>
            </label>
            <label>Status
                <select value={status} onChange={event => setStatus(event.target.value)}>
                    <option value="open">Open requests</option>
                    <option value="pending">Pending</option>
                    <option value="acknowledged">Acknowledged</option>
                    <option value="resolved">Resolved</option>
                    <option value="all">All statuses</option>
                </select>
            </label>
        </div>
        {hiddenEmergencies > 0 &&
            <div className="emergency-filter-notice">
                <strong>{hiddenEmergencies} pending emergency {hiddenEmergencies === 1 ? "request" : "requests"} outside the current filters.</strong>
                <button type="button" onClick={() => { setPatient("all"); setStatus("pending"); }}>Show pending requests</button>
            </div>}
        {connectionError && <p role="alert">{connectionError}</p>}
        {actionError && <p role="alert">{actionError} <button onClick={() => setActionError("")}>Dismiss</button></p>}
        {!loaded && !connectionError && <p>Loading requests…</p>}
        {loaded && !visible.length && <div className="request-empty"><strong>No matching requests</strong><p>New confirmed requests will appear here. Change the filters to review other requests.</p></div>}
        <div className="request-feed-list">
            {visible.map(row => <article className={"request-feed-card need-"+(needById[row.need]?.category || "basic")} key={row.id}>
                <div className="request-feed-card-heading">
                    <strong className="request-need-title"><NeedIcon name={row.need} className="request-need-icon" />{needById[row.need]?.label || row.need} · {row.name}</strong>
                    <div className="request-badges">
                        {row.need === "help" && <span className="emergency-badge">Emergency</span>}
                        <span className={"request-status status-" + row.status}>{statuses[row.status] || row.status}</span>
                    </div>
                </div>
                <p>Room {row.room} · {row.source === "gaze" ? "Gaze confirmation" : "Manual confirmation"}</p>
                <small>Received {formatTime(row.created)}</small>
                <div className="request-actions">
                    <button type="button" aria-expanded={!!history[row.id]} onClick={() => toggleHistory(row.id)}>
                        {history[row.id] ? "Hide history" : "History"}
                    </button>
                    {row.status !== "resolved" && <button className="request-primary" type="button" disabled={busy !== null} onClick={() => advance(row)}>
                        {busy === row.id ? "Updating…" : row.status === "pending" ? "Acknowledge" : "Mark resolved"}
                    </button>}
                </div>
                {history[row.id] && <ol className="request-history">
                    {history[row.id].map(event => <li key={event.id}>{statuses[event.status] || event.status} · {formatTime(event.time)}</li>)}
                </ol>}
            </article>)}
        </div>
        <p className="request-care-note">For water requests, assess swallowing safety and fluid restrictions before offering oral fluids.</p>
    </section>;
}
