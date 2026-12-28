import { useCallback, useEffect, useState } from "react";
import { mediaApi } from "./liveMedia";
import "./FaceMonitorAlertFeed.css";

export default function FaceMonitorAlertFeed({ patientId = null }) {
    const [alerts, setAlerts] = useState([]);
    const [error, setError] = useState("");
    const [busy, setBusy] = useState(null);

    const refresh = useCallback(async () => {
        try {
            setAlerts(await mediaApi("/care/face-monitor/alerts"));
            setError("");
        } catch {
            setError("Face monitor alerts are unavailable. Check the backend.");
        }
    }, []);

    useEffect(() => {
        const initial = setTimeout(refresh, 0);
        const timer = setInterval(refresh, 2000);
        return () => { clearTimeout(initial); clearInterval(timer); };
    }, [refresh]);

    async function acknowledge(id) {
        setBusy(id);
        try {
            await mediaApi("/care/face-monitor/alerts/" + encodeURIComponent(id) + "/acknowledge", {});
            window.dispatchEvent(new CustomEvent("carebridge-alert-acknowledged", { detail: { kind: "face", id } }));
            await refresh();
        } catch {
            setError("Could not acknowledge the alert. Refresh and try again.");
        } finally {
            setBusy(null);
        }
    }

    const visibleAlerts = patientId == null ? alerts : alerts.filter(item => item.patient_id === patientId);
    const pending = visibleAlerts.filter(item => !item.acknowledged).length;
    return <section className="face-alert-feed" aria-label="Face monitor alerts">
        <div className="face-alert-heading">
            <div><span className="workspace-eyebrow">Patient observations</span><h2>Face monitor alerts</h2></div>
            <strong>{pending} unacknowledged</strong>
        </div>
        <p>These camera observations are unvalidated. Check the patient directly and follow hospital procedures.</p>
        {error && <p role="alert">{error}</p>}
        {!error && visibleAlerts.length === 0 && <p>No face monitor alerts recorded.</p>}
        <div className="face-alert-list" aria-live="polite">
            {visibleAlerts.map(item => <article key={item.id}
                className={"face-alert-item " + (item.acknowledged ? "acknowledged" : "pending") +
                    (item.level === "CHECK NOW" ? " urgent" : "")}>
                <div className="face-alert-item-top">
                    <strong>{item.level}</strong>
                    <time dateTime={item.created}>{new Date(item.created).toLocaleString()}</time>
                </div>
                <strong>{item.name ? `${item.name} · Room ${item.room || "unassigned"}` : item.patient_code}</strong>
                <span>{item.reason.replaceAll("_", " ")}</span>
                {item.duration_seconds != null && <small>Condition persisted for the configured {item.duration_seconds} seconds before alerting.</small>}
                {item.pain_percent != null && <small>PAIN meter at alert: {item.pain_percent}%</small>}
                {(item.score != null || item.feeling || item.movements?.length > 0) && <small>
                    Recorded cues: {item.score == null ? "score unavailable" : `face score ${item.score}/2`}
                    {item.feeling ? ` · looks ${item.feeling}` : ""}
                    {item.movements?.length ? ` · ${item.movements.join(", ")}` : ""}
                </small>}
                <small>{item.acknowledged ? `Acknowledged${item.acknowledged_at ? " · " + new Date(item.acknowledged_at).toLocaleString() : ""}` : "Needs bedside review"}</small>
                {!item.acknowledged && <button className="workspace-button" disabled={busy === item.id}
                    onClick={() => acknowledge(item.id)}>{busy === item.id ? "Saving…" : "Acknowledge"}</button>}
            </article>)}
        </div>
    </section>;
}
