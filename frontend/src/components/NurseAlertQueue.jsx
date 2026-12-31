import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { buildNurseQueue } from "./nurseQueueOrder";
import NeedIcon from "./NeedIcon";
import "./NurseAlertQueue.css";

const sources = {
    requests: "/care/requests",
    face: "/care/face-monitor/alerts?queue=true",
    body: "/care/body-monitor/alerts?queue=true",
    noise: "/care/noise-alerts?queue=true",
};
const emptyData = { requests: [], face: [], body: [], noise: [] };
const sourceFor = { request: "requests", face: "face", body: "body", noise: "noise" };

function formatTime(value) {
    const date = new Date(value);
    return value && !Number.isNaN(date.getTime()) ? date.toLocaleString("en-GB", { hour12: false }) : "Time unavailable";
}


function QueueIcon({ item }) {
    if (item.kind === "request") return <NeedIcon name={item.row.need} className="nurse-queue-icon" />;
    return <svg className="nurse-queue-icon" viewBox="0 0 24 24" fill="none" stroke="currentColor"
        strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
        {item.kind === "noise" ? <><rect x="9" y="2" width="6" height="13" rx="3" />
            <path d="M5 11a7 7 0 0 0 14 0M12 18v4m-4 0h8" /></>
            : item.kind === "face" ? <><circle cx="12" cy="12" r="9" />
                <path d="M8 10h1m6 0h1m-8 6q4-4 8 0" /></>
            : <path d="M2 12h5l3-7 4 14 3-7h5" />}
    </svg>;
}

function MonitorSummaries({ snapshot }) {
    const sections = [
        ["noise", "Audio monitoring", "Microphone level alerts",
            "Digital microphone levels can include room noise. Check the patient and surroundings as appropriate.", "microphone level"],
        ["face", "Patient observations", "Face monitor alerts",
            "These camera observations are unvalidated. Check the patient directly and follow hospital procedures.", "face monitor"],
        ["body", "Patient observations", "Breathing & movement alerts",
            "These camera observations are unvalidated. Check the patient directly and follow hospital procedures.", "body monitor"],
    ];
    const requests = snapshot.data.requests;
    const counts = [
        ["emergency", "Pending emergencies", requests.filter(r => r.need === "help" && r.status === "pending").length],
        ["pending", "Pending requests", requests.filter(r => r.status === "pending").length],
        ["acknowledged", "Acknowledged", requests.filter(r => r.status === "acknowledged").length],
    ];
    return <>
        <div className="nurse-monitor-summaries">
            {sections.map(([key, eyebrow, title, description, short]) => {
                const count = snapshot.data[key].filter(row => !row.acknowledged && !row.resolved_at).length;
                const available = snapshot.loaded && !snapshot.errors[key];
                return <section className="nurse-monitor-summary" key={key}>
                    <div className="nurse-monitor-summary-heading">
                        <div><span className="workspace-eyebrow">{eyebrow}</span><h2>{title}</h2></div>
                        <span>{available ? count : "—"} unacknowledged</span>
                    </div>
                    <p>{description}</p>
                    {available && count === 0 && <p>No {short} alerts awaiting acknowledgement.</p>}
                    {snapshot.errors[key] && <p role="status">Updates unavailable.</p>}
                </section>;
            })}
        </div>
        <div className="nurse-request-totals">
            {counts.map(([key, label, count]) => <div className={"nurse-request-total " + key} key={key}>
                <span>{label}</span><strong>{snapshot.loaded && !snapshot.errors.requests ? count : "—"}</strong><small>All patients</small>
            </div>)}
        </div>
    </>;
}

export default function NurseAlertQueue() {
    const [snapshot, setSnapshot] = useState({ data: emptyData, errors: {}, loaded: false, updated: null });
    const [busy, setBusy] = useState(null);
    const [confirming, setConfirming] = useState(null);
    const [actionError, setActionError] = useState("");
    const [histories, setHistories] = useState({});
    const inFlight = useRef(null);
    const changing = useRef(false);

    const refresh = useCallback(async () => {
        if (inFlight.current || changing.current) return;
        const controller = new AbortController();
        inFlight.current = controller;
        let timedOut = false;
        const timeout = setTimeout(() => { timedOut = true; controller.abort(); }, 8000);
        try {
            const entries = Object.entries(sources);
            const results = await Promise.allSettled(entries.map(async ([, url]) => {
                const response = await fetch(url, { signal: controller.signal });
                if (!response.ok) throw new Error();
                const data = await response.json();
                if (!Array.isArray(data)) throw new Error();
                return data;
            }));
            if (inFlight.current !== controller || (controller.signal.aborted && !timedOut)) return;
            setSnapshot(previous => {
                const data = { ...previous.data };
                const errors = {};
                let succeeded = false;
                entries.forEach(([name], index) => {
                    if (results[index].status === "fulfilled") {
                        data[name] = results[index].value;
                        succeeded = true;
                    } else errors[name] = true;
                });
                return { data, errors, loaded: true, updated: succeeded ? new Date() : previous.updated };
            });
        } finally {
            clearTimeout(timeout);
            if (inFlight.current === controller) inFlight.current = null;
        }
    }, []);

    useEffect(() => {
        const initial = setTimeout(refresh, 0);
        const timer = setInterval(refresh, 3000);
        return () => {
            clearTimeout(initial);
            clearInterval(timer);
            inFlight.current?.abort();
            inFlight.current = null;
        };
    }, [refresh]);

    const queue = useMemo(() => buildNurseQueue(snapshot.data), [snapshot.data]);
    const emergencies = queue.filter(item => item.emergency).length;
    const failedSources = Object.keys(snapshot.errors);

    async function toggleHistory(id) {
        if (histories[id]) {
            setHistories(previous => { const next = { ...previous }; delete next[id]; return next; });
            return;
        }
        try {
            const response = await fetch("/care/requests/" + encodeURIComponent(id) + "/history");
            if (!response.ok) throw new Error();
            const events = await response.json();
            setHistories(previous => ({ ...previous, [id]: events }));
        } catch {
            setActionError("Request history could not be loaded.");
        }
    }
    async function advance(item) {
        if (changing.current || snapshot.errors[sourceFor[item.kind]]) return;
        changing.current = true;
        inFlight.current?.abort();
        inFlight.current = null;
        setBusy(item.key);
        setActionError("");
        const id = encodeURIComponent(item.row.id);
        let url, body;
        if (item.kind === "request") {
            url = "/care/requests/" + id + "/transition";
            body = { version: item.row.version, status: item.status === "pending" ? "acknowledged" : "resolved" };
        } else {
            url = item.kind === "noise" ? "/care/noise-alerts/" + id + (item.status === "acknowledged" ? "/resolve" : "/acknowledge")
                : "/care/" + (item.kind === "face" ? "face" : "body") + "-monitor/alerts/" + id + (item.status === "acknowledged" ? "/resolve" : "/acknowledge");
            body = item.kind === "noise" && item.status !== "acknowledged" ? { acknowledged: true } : {};
        }
        try {
            const response = await fetch(url, {
                method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body),
            });
            if (!response.ok) throw new Error(response.status === 409 ? "This item changed. Review the refreshed queue." : "The update could not be confirmed. Review the queue before retrying.");
            await response.json();
            if (item.kind === "face" || item.kind === "body" || (item.kind === "request" && item.emergency)) {
                window.dispatchEvent(new CustomEvent("carebridge-alert-acknowledged", {
                    detail: { kind: item.kind === "request" ? "help" : item.kind, id: String(item.row.id) },
                }));
            }
            setConfirming(null);
        } catch (error) {
            setActionError(error.message || "The update could not be confirmed.");
            setConfirming(null);
        } finally {
            changing.current = false;
            setBusy(null);
            await refresh();
        }
    }

    return <div className={"nurse-queue-workspace" + (emergencies ? " has-emergency" : "")}><MonitorSummaries snapshot={snapshot} /><section className="nurse-alert-queue" aria-label="All patient alert queue">
        <div className="nurse-queue-heading">
            <div><span className="workspace-eyebrow">All patients</span><h2>Request and alert queue</h2>
                <p>Emergency requests first, then the oldest open alerts across patients.</p></div>
            <button type="button" className="workspace-button" onClick={refresh} disabled={!!busy}>Refresh</button>
        </div>
        <div className="nurse-queue-counts">
            <span className="nurse-queue-emergencies">{snapshot.loaded ? emergencies : "—"} emergencies</span>
            <span>{snapshot.loaded ? queue.length : "—"} open items</span>
            <span>{snapshot.updated ? "Updated " + snapshot.updated.toLocaleTimeString() : "Connecting"}</span>
        </div>
        {failedSources.length > 0 && <p className="nurse-queue-error" role="alert">
            Updates unavailable for {failedSources.join(", ")}. Previously loaded items may be out of date.
        </p>}
        {actionError && <p className="nurse-queue-error" role="alert">{actionError}</p>}
        {!snapshot.loaded && <p role="status">Loading alerts…</p>}
        {snapshot.loaded && !queue.length && !failedSources.length &&
            <div className="nurse-queue-empty" role="status"><strong>No open alerts</strong><p>New alerts will appear here automatically.</p></div>}
        <div className="nurse-queue-list">
            {queue.map(item => <article key={item.key}
                className={"nurse-queue-item " + (item.emergency ? "is-emergency" : item.kind === "request" ? "queue-" + (item.row.need === "discomfort" || item.row.need === "reposition" ? "comfort" : "basic") : "queue-observation")}>
                <div className="nurse-queue-item-top">
                    <div className="nurse-queue-title"><QueueIcon item={item} /><div><span className="nurse-queue-type">{item.title}</span><h3>{item.patient} <span>· {item.room}</span></h3></div></div>
                    <span className="nurse-queue-status">{item.status === "acknowledged" ? "Acknowledged" : "Pending"}</span>
                </div>
                
                <div className="nurse-queue-meta">
                    {item.kind === "request" && <span>Request #{item.row.id} · Received </span>}<time dateTime={item.created}>{formatTime(item.created)}</time>
                    
                    {item.kind !== "request" && <span>· {item.detail} · Unvalidated observation</span>}
                </div>
                {confirming === item.key ? <div className="nurse-queue-confirm">
                    <p>Confirm this alert has been addressed.</p>
                    <button className="workspace-button" disabled={!!busy || !!snapshot.errors[sourceFor[item.kind]]}
                        onClick={() => advance(item)}>Confirm resolution</button>
                    <button className="workspace-button" onClick={() => setConfirming(null)}>Cancel</button>
                </div> : <div className="nurse-queue-actions">
                    {item.kind === "request" && <button type="button" className="workspace-button"
                        aria-expanded={!!histories[item.row.id]} onClick={() => toggleHistory(item.row.id)}>
                        {histories[item.row.id] ? "Hide history" : "History"}
                    </button>}
                    <button type="button" className="workspace-button queue-primary"
                        disabled={!!busy || !!snapshot.errors[sourceFor[item.kind]]}
                        onClick={() => item.status === "acknowledged"
                            ? setConfirming(item.key) : advance(item)}>
                        {busy === item.key ? "Saving…" : item.status === "acknowledged"
                            ? "Mark resolved" : "Acknowledge"}
                    </button>
                </div>}
                {item.kind === "request" && histories[item.row.id] && <ol className="nurse-queue-history">
                    {histories[item.row.id].map(event => <li key={event.id}>
                        {event.status} · {formatTime(event.time)}
                    </li>)}
                </ol>}
            </article>)}
        </div>
    </section></div>;
}
