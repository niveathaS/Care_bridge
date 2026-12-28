import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { needById } from "./communicationNeeds";
import NeedIcon from "./NeedIcon";
import "./PatientRequestFeed.css";

const labels = { pending: "Pending", acknowledged: "Acknowledged", resolved: "Resolved" };
const views = [
    ["open", "Open"], ["emergency", "Emergency"], ["pending", "Pending"],
    ["acknowledged", "Acknowledged"], ["resolved", "Resolved"], ["all", "All"],
];

function formatTime(value) {
    const date = new Date(value);
    return Number.isNaN(date.getTime()) ? "Time unavailable" : date.toLocaleString();
}

export default function PatientRequestFeed({ patient, onSelectPatient, view, onViewChange }) {
    const [rows, setRows] = useState([]);
    const [loaded, setLoaded] = useState(false);
    const [connectionError, setConnectionError] = useState("");
    const [actionError, setActionError] = useState("");
    const [lastUpdated, setLastUpdated] = useState(null);
    const [busy, setBusy] = useState(null);
    const [confirming, setConfirming] = useState(null);
    const [history, setHistory] = useState({});
    const controller = useRef(null);
    const busyRef = useRef(false);

    const refresh = useCallback(async () => {
        if (controller.current) return;
        const current = new AbortController();
        controller.current = current;
        let timedOut = false;
        const timeout = setTimeout(() => { timedOut = true; current.abort(); }, 8000);
        try {
            const response = await fetch("/care/requests", { signal: current.signal });
            if (!response.ok) throw new Error();
            const data = await response.json();
            if (controller.current !== current) return;
            setRows(data);
            setLoaded(true);
            setLastUpdated(new Date());
            setConnectionError("");
        } catch {
            if (!current.signal.aborted || timedOut) setConnectionError("Request updates are unavailable. Displayed information may be out of date.");
        } finally {
            clearTimeout(timeout);
            if (controller.current === current) controller.current = null;
        }
    }, []);

    useEffect(() => {
        const initial = setTimeout(refresh, 0);
        const timer = setInterval(() => { if (!busyRef.current) refresh(); }, 3000);
        return () => {
            clearTimeout(initial);
            clearInterval(timer);
            controller.current?.abort();
            controller.current = null;
        };
    }, [refresh]);

    const scopedRows = useMemo(() => patient ? rows.filter(row => row.patient_id === patient.id) : rows, [rows, patient]);

    const counts = useMemo(() => ({
        emergency: scopedRows.filter(r => r.need === "help" && r.status === "pending").length,
        pending: scopedRows.filter(r => r.status === "pending").length,
        acknowledged: scopedRows.filter(r => r.status === "acknowledged").length,
    }), [scopedRows]);
    const visible = useMemo(() => rows.filter(row => {
        if (patient && row.patient_id !== patient.id) return false;
        if (view === "all") return true;
        if (view === "open") return row.status !== "resolved";
        if (view === "emergency") return row.need === "help" && row.status === "pending";
        return row.status === view;
    }).sort((a, b) => {
        const rank = row => row.status === "pending" && row.need === "help" ? 0 : row.status === "pending" ? 1 : 2;
        return rank(a) - rank(b) || new Date(a.created) - new Date(b.created);
    }), [rows, patient, view]);

    const hiddenEmergencies = scopedRows.filter(row => row.need === "help" && row.status === "pending" &&
        !visible.some(item => item.id === row.id)).length;

    function chooseView(next) {
        onViewChange(next);
        setConfirming(null);
    }

    function showGlobal(next) {
        if (!patient) onSelectPatient(null);
        chooseView(next);
    }

    async function advance(row) {
        if (busyRef.current || connectionError) return;
        busyRef.current = true;
        setBusy(row.id);
        setActionError("");
        controller.current?.abort();
        controller.current = null;
        try {
            const response = await fetch("/care/requests/" + row.id + "/transition", {
                method: "POST", headers: { "Content-Type": "application/json" },
                body: JSON.stringify({ version: row.version, status: row.status === "pending" ? "acknowledged" : "resolved" }),
            });
            if (!response.ok) throw new Error(response.status === 409 ? "This request changed. Review the updated status." : "Could not update this request.");
            const updated = await response.json();
            if (row.need === "help" && updated.status !== "pending") {
                window.dispatchEvent(new CustomEvent("carebridge-alert-acknowledged", { detail: { kind: "help", id: String(row.id) } }));
            }
            setRows(previous => previous.map(item => item.id === updated.id ? updated : item));
            setHistory(previous => { const next = { ...previous }; delete next[row.id]; return next; });
            setConfirming(null);
        } catch (error) {
            setActionError(error.message === "This request changed. Review the updated status." ? error.message : "Update could not be confirmed. Review the refreshed request.");
            setConfirming(null);
        } finally {
            await refresh();
            busyRef.current = false;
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
        } catch { setActionError("Request history could not be loaded."); }
    }

    return <section id="request-queue" className="request-workspace" aria-label="Patient request workspace">
        <div className="queue-summary" aria-label={patient ? "Selected patient request totals" : "All patient request totals"}>
            {[["emergency", "Pending emergencies", counts.emergency], ["pending", "Pending requests", counts.pending],
                ["acknowledged", "Acknowledged", counts.acknowledged]].map(([key, label, count]) =>
                <button type="button" key={key} className={"summary-tile summary-" + key}
                    onClick={() => showGlobal(key)} disabled={!loaded}>
                    <span>{label}</span><strong>{loaded ? count : "—"}</strong>
                    <small>{connectionError ? "Last known" : patient ? patient.name : "All patients"}</small>
                </button>
            )}
        </div>
        <div className="queue-panel">
            <div className="queue-heading">
                <div><span className="workspace-eyebrow">Request queue</span>
                    <h2>{patient ? patient.name : "All patients"}</h2>
                    <p>{patient ? "Room " + patient.room : "Confirmed patient communication requests"}</p>
                </div>
                <button type="button" className="workspace-button" onClick={refresh}>Refresh</button>
            </div>
            <div className="queue-connection" role="status">
                <span className={"connection-dot" + (connectionError || !loaded ? " is-muted" : "")} />
                {connectionError ? "Updates interrupted" : lastUpdated ? "Updated " + lastUpdated.toLocaleTimeString() : "Connecting"}
            </div>
            {connectionError && <p className="queue-error" role="alert">{connectionError}</p>}
            {hiddenEmergencies > 0 && <div className="queue-emergency-notice">
                <strong>{hiddenEmergencies} pending {hiddenEmergencies === 1 ? "emergency is" : "emergencies are"} outside this view.</strong>
                <button type="button" className="workspace-button" onClick={() => showGlobal("emergency")}>View emergencies</button>
            </div>}
            {actionError && <div className="queue-error" role="alert">{actionError}
                <button type="button" className="workspace-button" onClick={() => setActionError("")}>Dismiss</button></div>}
            <div className="queue-filters" role="group" aria-label="Filter request status">
                {views.map(([key, label]) => <button type="button" key={key}
                    aria-pressed={view === key} onClick={() => chooseView(key)}>{label}</button>)}
            </div>
            {!loaded && !connectionError && <p className="queue-empty">Loading requests…</p>}
            {loaded && !visible.length && !connectionError &&
                <div className="queue-empty"><strong>No matching requests</strong><p>Try another status.</p></div>}
            <div className="queue-list">
                {visible.map(row => <article key={row.id} className={"queue-card queue-" + (needById[row.need]?.category || "basic")}>
                    <div className="queue-card-top">
                        <div className="queue-card-title">
                            <NeedIcon name={row.need} className="queue-icon" />
                            <div><span className="queue-type">{needById[row.need]?.label || row.need}</span>
                                <h3>{row.name} <span>· Room {row.room}</span></h3></div>
                        </div>
                        <span className="queue-status">{labels[row.status] || row.status}</span>
                    </div>
                    <p className="queue-meta">Request #{row.id} · Received {formatTime(row.created)}</p>
                    <div className="queue-actions">
                        <button type="button" onClick={() => toggleHistory(row.id)} aria-expanded={!!history[row.id]}>
                            {history[row.id] ? "Hide history" : "History"}
                        </button>
                        {row.status === "pending" && <button type="button" className="queue-action-primary"
                            disabled={busy !== null || !!connectionError} onClick={() => advance(row)}>
                            {busy === row.id ? "Updating…" : "Acknowledge"}
                        </button>}
                        {row.status === "acknowledged" && confirming !== row.id &&
                            <button type="button" className="queue-action-primary" disabled={busy !== null || !!connectionError}
                                onClick={() => setConfirming(row.id)}>Mark resolved</button>}
                    </div>
                    {confirming === row.id && <div className="resolution-confirm">
                        <p>Confirm that this request has been addressed.</p>
                        <div className="queue-actions">
                            <button type="button" className="queue-action-primary" disabled={busy !== null || !!connectionError}
                                onClick={() => advance(row)}>Confirm resolution</button>
                            <button type="button" onClick={() => setConfirming(null)}>Cancel</button>
                        </div>
                    </div>}
                    {history[row.id] && <ol className="queue-history">
                        {history[row.id].map(event => <li key={event.id}>{labels[event.status] || event.status} · {formatTime(event.time)}</li>)}
                    </ol>}
                </article>)}
            </div>
        </div>
    </section>;
}
