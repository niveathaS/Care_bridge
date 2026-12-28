import { useCallback, useEffect, useState } from "react";
import { mediaApi } from "./liveMedia";
import "./NoiseAlertFeed.css";

export default function NoiseAlertFeed({ patientId = null }) {
    const [alerts, setAlerts] = useState([]);
    const [error, setError] = useState("");
    const [busy, setBusy] = useState(null);
    const refresh = useCallback(async () => {
        try {
            setAlerts(await mediaApi("/care/noise-alerts"));
            setError("");
        } catch { setError("Microphone alerts are unavailable. Check the backend."); }
    }, []);
    useEffect(() => {
        const initial = setTimeout(refresh, 0);
        const timer = setInterval(refresh, 2000);
        return () => { clearTimeout(initial); clearInterval(timer); };
    }, [refresh]);

    async function acknowledge(id) {
        setBusy(id);
        try {
            await mediaApi("/care/noise-alerts/" + id + "/acknowledge", { acknowledged: true });
            await refresh();
        } catch { setError("Could not acknowledge the alert. Try again."); }
        finally { setBusy(null); }
    }

    const visibleAlerts = patientId == null ? alerts : alerts.filter(item => item.patient_id === patientId);

    return <section className="noise-alert-feed" aria-label="Microphone level alerts">
        <div className="noise-alert-heading">
            <div><span className="workspace-eyebrow">Audio monitoring</span><h2>Microphone level alerts</h2></div>
            <span>{visibleAlerts.filter(item => !item.acknowledged).length} unacknowledged</span>
        </div>
        <p>Digital microphone levels can include room noise. Check the patient and surroundings as appropriate.</p>
        {error && <p role="alert">{error}</p>}
        {!error && visibleAlerts.length === 0 && <p>No microphone level alerts recorded.</p>}
        <div className="noise-alert-list" aria-live="polite">
            {visibleAlerts.map(item => <article key={item.id} className={"noise-alert-item" + (!item.acknowledged ? " pending" : "")}>
                <strong>{item.name} - Room {item.room}</strong>
                <span>Elevated microphone level - {item.level} dBFS (threshold {item.threshold} dBFS for {item.duration}s).</span>
                <small>{new Date(item.created).toLocaleString()} - {item.acknowledged ? "Acknowledged" : "Review requested"}</small>
                {!item.acknowledged && <button className="workspace-button" disabled={busy === item.id}
                    onClick={() => acknowledge(item.id)}>Acknowledge</button>}
            </article>)}
        </div>
    </section>;
}
