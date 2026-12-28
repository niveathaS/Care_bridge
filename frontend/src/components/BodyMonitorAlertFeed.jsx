import { useCallback, useEffect, useState } from "react";
import { mediaApi } from "./liveMedia";
import "./FaceMonitorAlertFeed.css";

export default function BodyMonitorAlertFeed({ patientId = null }) {
    const [items, setItems] = useState([]);
    const [error, setError] = useState("");
    const [busy, setBusy] = useState(null);
    const refresh = useCallback(async () => {
        try { setItems(await mediaApi("/care/body-monitor/alerts")); setError(""); }
        catch { setError("Body monitor alerts are unavailable. Check the backend."); }
    }, []);
    useEffect(() => { refresh(); const timer = setInterval(refresh, 1800); return () => clearInterval(timer); }, [refresh]);
    async function acknowledge(id) {
        setBusy(id);
        try { await mediaApi(`/care/body-monitor/alerts/${encodeURIComponent(id)}/acknowledge`, {}); window.dispatchEvent(new CustomEvent("carebridge-alert-acknowledged", { detail: { kind: "body", id } })); await refresh(); }
        catch { setError("Could not acknowledge this alert. Refresh and try again."); }
        finally { setBusy(null); }
    }
    const visibleAlerts = patientId == null ? items : items.filter(item => item.patient_id === patientId);
    const pending = visibleAlerts.filter(item => !item.acknowledged).length;
    return <section className="face-alert-feed" aria-label="Breathing and movement alerts">
        <div className="face-alert-heading"><div><span className="workspace-eyebrow">Patient observations</span><h2>Breathing &amp; movement alerts</h2></div><strong>{pending} unacknowledged</strong></div>
        <p>These camera observations are unvalidated. Check the patient directly and follow hospital procedures.</p>
        {error && <p role="alert">{error}</p>}{!error && visibleAlerts.length === 0 && <p>No body monitor alerts recorded.</p>}
        <div className="face-alert-list" aria-live="polite">{visibleAlerts.map(item => <article key={item.id} className={`face-alert-item ${item.acknowledged ? "acknowledged" : "pending"} ${item.level === "CHECK NOW" ? "urgent" : ""}`}>
            <div className="face-alert-item-top"><strong>{item.level}</strong><time>{new Date(item.created).toLocaleString()}</time></div>
            <strong>{item.name ? `${item.name} · Room ${item.room || "unassigned"}` : item.patient_code}</strong>
            <span>{item.reason}</span><small>{item.acknowledged ? `Acknowledged${item.acknowledged_at ? ` · ${new Date(item.acknowledged_at).toLocaleString()}` : ""}` : "Needs bedside review"}</small>
            {!item.acknowledged && <button className="workspace-button" disabled={busy === item.id} onClick={() => acknowledge(item.id)}>{busy === item.id ? "Saving…" : "Acknowledge"}</button>}
        </article>)}</div>
    </section>;
}
