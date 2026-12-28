import { useEffect, useRef, useState } from "react";
import { mediaApi } from "./liveMedia";
import "./SoundMonitor.css";

// Microphone panel under the face monitor. It listens while the face monitor runs.
export default function SoundMonitor({ running, patientCode, patientId }) {
    const [consent, setConsent] = useState(false);
    const [status, setStatus] = useState(null);
    const [message, setMessage] = useState("");
    const [summary, setSummary] = useState("");
    const consentRef = useRef(false);

    useEffect(() => {
        if (!running) return undefined;
        let live = true;
        let timer;
        async function poll() {
            try {
                const data = await mediaApi("/care/sound-monitor/status");
                if (live) setStatus(data);
            } catch { if (live) setMessage("Microphone status could not be read. Check the backend."); }
            if (live) timer = setTimeout(poll, 500);
        }
        async function listen() {
            setSummary("");
            setMessage("");
            try {
                await mediaApi("/care/sound-monitor/start", {
                    patient: patientCode, patient_id: patientId, save_clips: consentRef.current,
                });
            } catch (error) { if (live) setMessage(error.message); }
            if (live) poll();
        }
        listen();
        return () => {
            live = false;
            clearTimeout(timer);
            setStatus(null);
            fetch("/care/sound-monitor/stop", {
                method: "POST", keepalive: true, headers: { "Content-Type": "application/json" }, body: "{}",
            }).then(response => response.json()).then(data => setSummary(data.summary || "")).catch(() => {});
        };
    }, [running, patientCode, patientId]);

    function changeConsent(event) {
        const value = event.target.checked;
        consentRef.current = value;
        setConsent(value);
        mediaApi("/care/sound-monitor/consent", { save_clips: value })
            .catch(() => setMessage("The recording choice could not be saved."));
    }

    const listening = Boolean(status?.listening);
    const events = status?.events || [];
    const loudness = Math.max(0, Math.min(100, (20 * Math.log10((status?.level || 0) + 1e-6) + 60) * 2));

    return <section className="sound-monitor" aria-label="Patient sounds">
        <div className="sound-heading">
            <strong>Patient sounds</strong>
            <span className={listening ? "live" : ""}>{listening ? "Microphone listening" : "Microphone off"}</span>
        </div>
        <div className="sound-meter" title="Loudness"><span style={{ width: `${loudness}%` }} /></div>
        {status?.alert && <p className={"sound-alert " + (status.alert.level === "CHECK NOW" ? "urgent" : "soon")} role="alert">
            <strong>{status.alert.level}</strong> {status.alert.reason.replace("SOUND: ", "")} at {status.alert.time}
        </p>}
        <p className="sound-now">{status?.hearing ? `Hearing: ${status.hearing}` : listening ? "No patient sound right now." : "Starts with the face monitor."}</p>
        {events.length > 0 && <ul className="sound-events">
            {events.map(item => <li key={item.id}>
                <time>{item.time}</time>
                <strong>{item.type}</strong>
                {item.level && <em>{item.level}</em>}
                {item.clip && <audio controls preload="none" src={"/care/sound-monitor/clips/" + item.clip} />}
            </li>)}
        </ul>}
        {status?.categories && <details className="sound-overview">
            <summary>Sound categories and session counts</summary>
            <p>Counts are classified sound events, not a clinical diagnosis.</p>
            <dl>{status.categories.map(kind => <div key={kind}>
                <dt>{kind}<small>{status.alert_rules?.[kind]}</small></dt><dd>{status.counts?.[kind] || 0}</dd>
            </div>)}</dl>
            <p>Alerts issued: {status.alert_count ?? 0}</p>
        </details>}

        <label className="sound-consent">
            <input type="checkbox" checked={consent} onChange={changeConsent} />
            The patient or family agreed: save a short clip of each human sound
        </label>
        <p className="sound-note">Only human sounds are listed. The microphone cannot tell who made them, so keep it close to the patient. Unvalidated: check the patient directly.</p>
        {(message || status?.error) && <p className="sound-error" role="alert">{status?.error || message}</p>}
        {status && status.saved_to_record === false && <p className="sound-error" role="alert">A sound could not be saved to the patient record or nurse list.</p>}
        {summary && !listening && <pre className="sound-summary">{summary}</pre>}
    </section>;
}


